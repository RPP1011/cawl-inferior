"""Optional image readers. These run in the host, outside the standard-library solver."""
from collections import defaultdict
from math import isqrt

import cv2
import numpy as np


def decode(data):
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Cannot decode image.")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def fit(rgb, side):
    h, w = rgb.shape[:2]
    ratio = side / max(w, h)
    width, height = max(1, round(w*ratio)), max(1, round(h*ratio))
    crop = cv2.resize(rgb, (width, height), interpolation=cv2.INTER_AREA)
    return crop, np.array([(side-width)//2, (side-height)//2])


def panels(rgb):
    """Read rectangular geometry in the 256-unit shared_vocab coordinate system."""
    from shared_vocab.structure import infer_structure
    crop, offset = fit(rgb, 256)
    structure = infer_structure(crop, offset, np.ones(crop.shape[:2], dtype=bool))
    return {"origin": "shared_vocab", "structure": {"panels": structure.get("panels", [])}}


def _marks(rgb, outline):
    # Measure the whole silhouette, including its outline. Use chroma only for color.
    colored = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)[:, :, 1] > 30
    ink = cv2.bitwise_not(cv2.inRange(rgb, (235, 235, 235), (255, 255, 255)))
    _, labels, stats, centers = cv2.connectedComponentsWithStats(ink if outline else colored.astype("uint8"))
    for index in sorted(range(1, len(stats)), key=lambda i: centers[i, 1]):
        x, y, w, h, area = stats[index]
        if area < 20:
            continue
        patch = labels[y:y+h, x:x+w] == index
        fill = patch & colored[y:y+h, x:x+w]
        if fill.sum() < 20:
            continue
        color = np.median(rgb[y:y+h, x:x+w][fill], axis=0)
        shape = cv2.resize(patch.astype("float32"), (24, 24), interpolation=cv2.INTER_AREA)
        yield centers[index].tolist(), color, shape


class Marks:
    """Learn inspectable color swatches and silhouette templates from labeled diagrams."""
    def __init__(self, examples, outline=True):
        self.outline = outline
        colors, shapes = defaultdict(list), defaultdict(list)
        for rgb, top_to_bottom in examples:
            marks = list(_marks(rgb, self.outline))
            if len(marks) != len(top_to_bottom):
                continue
            for (_, tint, mask), name in zip(marks, top_to_bottom):
                color, shape = name.split()
                colors[color].append(tint)
                shapes[shape].append(mask)
        if not colors:
            raise ValueError("Missing labeled diagram components.")
        self.colors = {name: np.mean(items, axis=0) for name, items in colors.items()}
        self.shapes = {name: np.mean(items, axis=0) for name, items in shapes.items()}

    def __call__(self, rgb):
        objects = []
        for position, color, shape in _marks(rgb, self.outline):
            tint = min(self.colors, key=lambda k: np.sum((color-self.colors[k])**2))
            kind = min(self.shapes, key=lambda k: np.sum((shape-self.shapes[k])**2))
            objects.append(dict(position=position, concept=f"{tint} {kind}", color=tint))
        return {"instances": objects, "origin": "silhouettes"}


COCO = ("person|bicycle|car|motorcycle|airplane|bus|train|truck|boat|traffic light|fire hydrant|"
        "stop sign|parking meter|bench|bird|cat|dog|horse|sheep|cow|elephant|bear|zebra|giraffe|"
        "backpack|umbrella|handbag|tie|suitcase|frisbee|skis|snowboard|sports ball|kite|baseball bat|"
        "baseball glove|skateboard|surfboard|tennis racket|bottle|wine glass|cup|fork|knife|spoon|"
        "bowl|banana|apple|sandwich|orange|broccoli|carrot|hot dog|pizza|donut|cake|chair|couch|"
        "potted plant|bed|dining table|toilet|tv|laptop|mouse|remote|keyboard|cell phone|microwave|"
        "oven|toaster|sink|refrigerator|book|clock|vase|scissors|teddy bear|hair drier|toothbrush").split("|")


def _color(crop):
    """Coarse color estimate from the central half of a detected box."""
    h, w = crop.shape[:2]
    patch = crop[h//4:h-h//4, w//4:w-w//4]
    rgb = np.median(patch.reshape(-1, 3), axis=0).astype("uint8")
    hue, sat, val = cv2.cvtColor(rgb.reshape(1, 1, 3), cv2.COLOR_RGB2HSV)[0, 0]
    if val < 55:
        return "black"
    if sat < 45:
        return "white" if val > 195 else "gray"
    if 5 <= hue < 24 and val < 165:
        return "brown"
    for boundary, name in [(6, "red"), (19, "orange"), (34, "yellow"), (86, "green"),
                           (128, "blue"), (149, "purple"), (172, "pink"), (180, "red")]:
        if hue < boundary:
            return name


class Photos:
    """CPU inference for the OpenCV Zoo NanoDet 416x416 ONNX model."""
    def __init__(self, model):
        self.net = cv2.dnn.readNetFromONNX(str(model))

    def __call__(self, rgb):
        crop, offset = fit(rgb, 416)
        x, y = offset
        h, w = crop.shape[:2]
        square = np.zeros((416, 416, 3), dtype="float32")
        square[y:y+h, x:x+w] = crop
        square -= (103.53, 116.28, 123.675)
        square /= (57.375, 57.12, 58.395)
        self.net.setInput(cv2.dnn.blobFromImage(square))
        # OpenCV versions return these outputs in different orders.
        outputs = {arr.shape[-2:]: arr.reshape(arr.shape[-2:])
                   for arr in self.net.forward(self.net.getUnconnectedOutLayersNames())}
        boxes, scores, classes = [], [], []
        for (n, channels), probs in outputs.items():
            if channels != len(COCO):
                continue
            best = probs.max(axis=1)
            keep = np.flatnonzero(best > 0.35)
            grid = isqrt(n)
            stride = 416 // grid
            centers = np.column_stack((keep % grid, keep // grid))*stride + (stride-1)/2
            # Each side is represented by a distribution over eight distances.
            logits = outputs[n, 32][keep].reshape(-1, 4, 8)
            weights = np.exp(logits - logits.max(axis=2, keepdims=True))
            dist = (weights @ np.arange(8)) / weights.sum(axis=2) * stride
            lo = np.maximum(centers - dist[:, :2], offset)
            hi = np.minimum(centers + dist[:, 2:], offset + (w, h))
            for i, a, b in zip(keep, lo.round().astype(int), hi.round().astype(int)):
                if np.all(b > a):
                    boxes.append([*a.tolist(), *(b-a).tolist()])
                    classes.append(int(probs[i].argmax()))
                    scores.append(float(best[i]))
        objects = []
        if boxes:
            for i in cv2.dnn.NMSBoxesBatched(boxes, scores, classes, 0.35, 0.6)[:64]:
                left, top, width, height = boxes[i]
                patch = crop[top-y:top-y+height, left-x:left-x+width]
                position = [(left+width/2)*256/416, (top+height/2)*256/416]
                objects.append(dict(concept=COCO[classes[i]], position=position,
                                    color=_color(patch), score=round(scores[i], 4)))
        return {"instances": objects, "origin": "nanodet"}
