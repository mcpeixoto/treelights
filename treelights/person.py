"""Find a person in a camera image, on this computer only. Uses Apple Vision on a Mac and MediaPipe elsewhere."""

import sys
import cv2, numpy as np

JOINTS = {"head_joint": "nose", "neck_1_joint": "neck", "root": "root"}
for side in ("left", "right"):
    JOINTS.update(
        {
            f"{side}_{a}_joint": f"{side}_{b}"
            for a, b in (
                ("shoulder_1", "shoulder"),
                ("forearm", "elbow"),
                ("hand", "wrist"),
                ("leg", "knee"),
                ("foot", "ankle"),
            )
        }
    )


class AppleVision:
    """Both engines take a JPEG and return (mask 0..1, {joint: (x, y)}) with y going up, or None."""

    def __init__(self):
        import objc, Quartz, Vision
        from Foundation import NSData

        self.objc, self.Q, self.V, self.data = objc, Quartz, Vision, NSData
        self.seg = Vision.VNGeneratePersonSegmentationRequest.alloc().initWithCompletionHandler_(None)
        self.seg.setQualityLevel_(1)
        self.seg.setOutputPixelFormat_(Quartz.kCVPixelFormatType_OneComponent8)
        self.pose = Vision.VNDetectHumanBodyPoseRequest.alloc().initWithCompletionHandler_(None)

    def __call__(self, jpg):
        Quartz, Vision = self.Q, self.V
        with self.objc.autorelease_pool():
            ok, err = (
                Vision.VNImageRequestHandler.alloc()
                .initWithData_options_(self.data.dataWithBytes_length_(jpg, len(jpg)), None)
                .performRequests_error_([self.seg, self.pose], None)
            )
            if not ok:
                return None
            pb = self.seg.results()[0].pixelBuffer()
            Quartz.CVPixelBufferLockBaseAddress(pb, 1)
            h, w, s = (
                Quartz.CVPixelBufferGetHeight(pb),
                Quartz.CVPixelBufferGetWidth(pb),
                Quartz.CVPixelBufferGetBytesPerRow(pb),
            )
            mask = (
                np.frombuffer(Quartz.CVPixelBufferGetBaseAddress(pb).as_buffer(h * s), np.uint8)
                .reshape(h, s)[:, :w]
                .astype(np.float32)
                / 255
            )
            Quartz.CVPixelBufferUnlockBaseAddress(pb, 1)
            joints = {}
            people = self.pose.results() or []
            if people:
                pts, _ = max(people, key=lambda q: q.confidence()).recognizedPointsForJointsGroupName_error_(
                    Vision.VNHumanBodyPoseObservationJointsGroupNameAll, None
                )
                for k, q in pts.items():
                    if str(k) in JOINTS and q.confidence() > 0.25:
                        joints[JOINTS[str(k)]] = (float(q.x()), float(q.y()))
        return mask, joints


class MediaPipe:
    IDS = {
        "nose": 0,
        "left_shoulder": 11,
        "right_shoulder": 12,
        "left_elbow": 13,
        "right_elbow": 14,
        "left_wrist": 15,
        "right_wrist": 16,
        "left_hip": 23,
        "right_hip": 24,
        "left_knee": 25,
        "right_knee": 26,
        "left_ankle": 27,
        "right_ankle": 28,
    }

    def __init__(self):
        import mediapipe

        self.net = mediapipe.solutions.pose.Pose(
            model_complexity=1, enable_segmentation=True, min_detection_confidence=0.5
        )

    def __call__(self, jpg):
        r = self.net.process(
            cv2.cvtColor(cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        )
        if r.segmentation_mask is None or not r.pose_landmarks:
            return None
        q = r.pose_landmarks.landmark
        J = {k: (q[i].x, 1 - q[i].y) for k, i in self.IDS.items() if q[i].visibility > 0.4}
        for new, a, b in (("neck", "left_shoulder", "right_shoulder"), ("root", "left_hip", "right_hip")):
            if a in J and b in J:
                J[new] = tuple((np.array(J[a]) + J[b]) / 2)
        J.pop("left_hip", 0)
        J.pop("right_hip", 0)
        return r.segmentation_mask.astype(np.float32), J


class Tracker:
    """Returns the person cut out and stretched to a 64 x 96 picture: mask, rgb and joints (x 0..1, y 0..1 up)."""

    def __init__(self, engine=None):
        self.find = (engine or (AppleVision if sys.platform == "darwin" else MediaPipe))()
        self.box = None
        self.J = {}
        self.miss = 0

    def __call__(self, jpg, flip=True):
        found = self.find(jpg)
        mask, joints = found if found else (np.zeros((96, 64), np.float32), {})
        im = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
        H, W = im.shape[:2]
        mask = cv2.resize(mask, (160, max(8, int(160 * H / W))))
        im = cv2.resize(im, mask.shape[::-1], interpolation=cv2.INTER_AREA)
        n, lab, st, _ = cv2.connectedComponentsWithStats((mask > 0.5).astype(np.uint8))
        if n < 2 or st[1:, 4].max() < mask.size * 0.006:
            self.miss += 1
            if self.miss > 8:
                self.box = None
                self.J = {}
            return None
        self.miss = 0
        x, y, bw, bh = st[1 + st[1:, 4].argmax(), :4]
        h, w = mask.shape
        cx = x + bw / 2
        width = max(bw * 1.08, bh * 0.62)
        box = np.array([cx - width / 2, y - bh * 0.03, width, bh * 1.06])
        self.box = box if self.box is None else self.box * 0.75 + box * 0.25
        x, y, bw, bh = self.box
        M = np.float32([[bw / 64, 0, x], [0, bh / 96, y]])
        cut = lambda a: cv2.warpAffine(a, M, (64, 96), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        m, rgb = cut(mask), cut(im)[:, :, ::-1] / 255.0
        J = {k: ((q[0] * w - x) / bw, 1 - ((1 - q[1]) * h - y) / bh) for k, q in joints.items()}
        if flip:
            m, rgb = m[:, ::-1], rgb[:, ::-1]
            J = {k: (1 - a, b) for k, (a, b) in J.items()}
        self.J = {k: tuple(np.array(self.J.get(k, q)) * 0.4 + np.array(q) * 0.6) for k, q in J.items()}
        return {"mask": m, "rgb": rgb, "joints": dict(self.J)}
