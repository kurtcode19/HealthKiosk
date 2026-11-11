"""Tiny pure-numpy CNN for LCD 7-segment digit recognition.

Trained offline from synthetically rendered 7-segment digits (no dataset, no
tensorflow/keras); ~42k params, forward in a few ms. Weights are cached in
digit_cnn_weights.npz next to this file.

    python digit_cnn.py   # (re)train + self-check
"""
import os

import cv2
import numpy as np

H, W = 32, 20
WEIGHTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'digit_cnn_weights.npz')

SEGMENTS = {'0': 'abcdef', '1': 'bc', '2': 'abdeg', '3': 'abcdg', '4': 'bcfg',
            '5': 'acdfg', '6': 'acdefg', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg'}

# Segment endpoints on a 10x15 cell, classic 7-segment geometry.
SEG_PTS = {'a': ((2, 2), (8, 2)), 'b': ((8, 2), (8, 6)), 'c': ((8, 9), (8, 13)),
           'd': ((2, 13), (8, 13)), 'e': ((2, 9), (2, 13)), 'f': ((2, 2), (2, 6)),
           'g': ((2, 7.5), (8, 7.5))}


def render_digit(digit, rng):
    """One synthetic 7-segment digit on a (H, W) float canvas in [0, 1]."""
    img = np.zeros((H, W), dtype=np.float32)
    slant = float(rng.uniform(-0.9, 0.9))
    thick = int(rng.integers(2, 4))
    stroke = float(rng.uniform(0.7, 1.0) if rng.random() < 0.12 else 1.0)
    ox, oy = float(rng.uniform(0.3, 1.6)), float(rng.uniform(0.7, 1.4))
    for s in SEGMENTS[digit]:
        (x1, y1), (x2, y2) = SEG_PTS[s]
        p1 = (int(ox + (x1 + slant * y1 / 15) * 1.85), int(oy + y1 * 1.9))
        p2 = (int(ox + (x2 + slant * y2 / 15) * 1.85), int(oy + y2 * 1.9))
        if rng.random() < 0.12:  # broken segment: gap punched in the middle
            t = float(rng.uniform(0.35, 0.65))
            g = float(rng.uniform(0.8, 2.2))
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            length = max(1e-6, (dx * dx + dy * dy) ** 0.5)
            ux, uy = dx / length, dy / length
            mx, my = p1[0] + t * dx, p1[1] + t * dy
            cv2.line(img, p1, (int(mx - g * ux), int(my - g * uy)), stroke, thick, cv2.LINE_AA)
            cv2.line(img, (int(mx + g * ux), int(my + g * uy)), p2, stroke, thick, cv2.LINE_AA)
        else:
            cv2.line(img, p1, p2, stroke, thick, cv2.LINE_AA)
    img = cv2.GaussianBlur(img, (0, 0), float(rng.uniform(0.3, 0.9)))
    img += rng.normal(0.0, float(rng.uniform(0.02, 0.12)),
                      img.shape).astype(np.float32)
    img += float(rng.uniform(0.0, 0.05))  # LCD backlight wash
    ang = float(rng.uniform(-4, 4))
    if abs(ang) > 0.3:
        m = cv2.getRotationMatrix2D((W / 2, H / 2), ang, 1.0)
        img = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR)
    return np.clip(img, 0.0, 1.0)


def _pipeline_digit(digit, rng):
    """render_digit + the pipeline's row degradation: extra blur, stronger
    tilt, then tight crop + letterbox exactly like segment_row_digits does at
    inference time, so training and inference see the same distribution."""
    img = render_digit(digit, rng)
    img = cv2.GaussianBlur(img, (0, 0), float(rng.uniform(0.3, 1.1)))
    ang = float(rng.uniform(-6, 6))
    if abs(ang) > 0.3:
        m = cv2.getRotationMatrix2D((W / 2, H / 2), ang, 1.0)
        img = cv2.warpAffine(img, m, (W, H), flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REPLICATE)
    img = np.clip(img, 0.0, 1.0)
    mask = img > float(rng.uniform(0.3, 0.7))  # simulate binarization loss
    if mask.sum() < 10:
        return _letterbox(mask)
    ys, xs = np.where(mask)
    return _letterbox(mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1])


def make_dataset(n, seed=0):
    rng = np.random.default_rng(seed)
    x = np.empty((n, 1, H, W), np.float32)
    y = np.empty(n, np.int64)
    for i in range(n):
        d = int(rng.integers(0, 10))
        x[i, 0] = _pipeline_digit(str(d), rng)
        y[i] = d
    return x, y


# ------------------------------------------------------------- conv helpers

def im2col(x, kh, kw, pad):
    n, c, h, w = x.shape
    oh, ow = h + 2 * pad - kh + 1, w + 2 * pad - kw + 1
    xp = np.pad(x, ((0, 0), (0, 0), (pad, pad), (pad, pad)))
    cols = np.empty((n, c * kh * kw, oh * ow), dtype=x.dtype)
    for ch in range(c):  # channel-major, matches W.reshape(f, c*kh*kw)
        for i in range(kh):
            for j in range(kw):
                cols[:, ch * kh * kw + i * kw + j, :] = xp[:, ch, i:i + oh, j:j + ow].reshape(n, oh * ow)
    return cols


def col2im(cols, shape, kh, kw, pad):
    n, c, h, w = shape
    oh, ow = h + 2 * pad - kh + 1, w + 2 * pad - kw + 1
    xp = np.zeros((n, c, h + 2 * pad, w + 2 * pad), dtype=cols.dtype)
    for ch in range(c):
        for i in range(kh):
            for j in range(kw):
                xp[:, ch, i:i + oh, j:j + ow] += cols[:, ch * kh * kw + i * kw + j, :].reshape(n, oh, ow)
    return xp[:, :, pad:pad + h, pad:pad + w]


def pool2(x):
    return x.reshape(x.shape[0], x.shape[1], x.shape[2] // 2, 2,
                     x.shape[3] // 2, 2).max(axis=(3, 5))


def pool2_back(dout, x):
    xr = x.reshape(x.shape[0], x.shape[1], x.shape[2] // 2, 2,
                   x.shape[3] // 2, 2)
    grad = xr.max(axis=(3, 5), keepdims=True) == xr
    return (dout[:, :, :, None, :, None] * grad).reshape(x.shape)


def softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


# ------------------------------------------------------------------ the net

class DigitNet:
    """conv(8) -> pool -> conv(16) -> pool -> fc(64) -> fc(10)."""

    def __init__(self, seed=0):
        rng = np.random.default_rng(seed)
        self.W1 = rng.normal(0, 0.1, (8, 1, 3, 3)).astype(np.float32)
        self.W2 = rng.normal(0, 0.1, (16, 8, 3, 3)).astype(np.float32)
        self.W3 = rng.normal(0, 0.1, (640, 64)).astype(np.float32)
        self.W4 = rng.normal(0, 0.1, (64, 10)).astype(np.float32)
        self.b1 = np.zeros(8, np.float32)
        self.b2 = np.zeros(16, np.float32)
        self.b3 = np.zeros(64, np.float32)
        self.b4 = np.zeros(10, np.float32)

    def save(self, path):
        np.savez(path, W1=self.W1, W2=self.W2, W3=self.W3, W4=self.W4,
                 b1=self.b1, b2=self.b2, b3=self.b3, b4=self.b4)

    @classmethod
    def load(cls, path):
        z = np.load(path)
        net = cls.__new__(cls)
        for name in ('W1', 'W2', 'W3', 'W4', 'b1', 'b2', 'b3', 'b4'):
            setattr(net, name, z[name])
        return net

    def forward(self, x):
        n = x.shape[0]
        cols1 = im2col(x, 3, 3, 1)
        o1 = np.einsum('fc,ncp->fnp', self.W1.reshape(8, 9), cols1) + self.b1[:, None, None]
        o1 = o1.transpose(1, 0, 2).reshape(n, 8, H, W)
        p1 = pool2(np.maximum(o1, 0))
        cols2 = im2col(p1, 3, 3, 1)
        o2 = np.einsum('fc,ncp->fnp', self.W2.reshape(16, 72), cols2) + self.b2[:, None, None]
        o2 = o2.transpose(1, 0, 2).reshape(n, 16, 16, 10)
        p2 = pool2(np.maximum(o2, 0))
        f = p2.reshape(n, -1)
        h3 = np.maximum(f @ self.W3 + self.b3, 0)
        logits = h3 @ self.W4 + self.b4
        return softmax(logits), (x, cols1, o1, cols2, o2, f, h3)

    def backward(self, probs, y, cache):
        x, cols1, o1, cols2, o2, f, h3 = cache
        n = y.shape[0]
        dlogits = probs.copy()
        dlogits[np.arange(n), y] -= 1.0
        dlogits /= n
        dW4 = h3.T @ dlogits
        db4 = dlogits.sum(0)
        dh3 = dlogits @ self.W4.T
        dh3[h3 <= 0] = 0
        dW3 = f.T @ dh3
        db3 = dh3.sum(0)
        dp2 = (dh3 @ self.W3.T).reshape(n, 16, 8, 5)
        dh2 = pool2_back(dp2, np.maximum(o2, 0))
        dh2[o2 <= 0] = 0
        do2f = dh2.reshape(n, 16, 160)
        dcols2 = np.einsum('nfp,fc->ncp', do2f, self.W2.reshape(16, 72))
        dW2 = np.einsum('ncp,nfp->fc', cols2, do2f).reshape(16, 8, 3, 3)
        db2 = dh2.sum((0, 2, 3))
        dp1 = col2im(dcols2, (n, 8, 16, 10), 3, 3, 1)
        dh1 = pool2_back(dp1, np.maximum(o1, 0))
        dh1[o1 <= 0] = 0
        do1f = dh1.reshape(n, 8, 640)
        dcols1 = np.einsum('nfp,fc->ncp', do1f, self.W1.reshape(8, 9))
        dW1 = np.einsum('ncp,nfp->fc', cols1, do1f).reshape(8, 1, 3, 3)
        db1 = dh1.sum((0, 2, 3))
        return dW1, dW2, dW3, dW4, db1, db2, db3, db4

    def predict(self, x):
        probs, _ = self.forward(x)
        best = probs.argmax(1)
        return best, probs[np.arange(x.shape[0]), best]


def train():
    print('rendering synthetic training set...')
    x, y = make_dataset(30000, seed=1)
    xv, yv = make_dataset(3000, seed=2)
    net = DigitNet()
    params = [net.W1, net.W2, net.W3, net.W4, net.b1, net.b2, net.b3, net.b4]
    vel = [np.zeros_like(p) for p in params]
    rng = np.random.default_rng(3)
    batch = 64
    for epoch in range(9):
        lr = 0.05 * (0.7 ** epoch)
        order = rng.permutation(len(x))
        for start in range(0, len(x), batch):
            idx = order[start:start + batch]
            probs, cache = net.forward(x[idx])
            grads = net.backward(probs, y[idx], cache)
            for p, g, v in zip(params, grads, vel):
                v *= 0.9
                v += g
                p -= lr * v
        digits, _ = net.predict(xv)
        acc = float((digits == yv).mean())
        print(f'epoch {epoch}: holdout accuracy {acc:.4f}')
        if acc > 0.995:
            break
    net.save(WEIGHTS_FILE)
    print(f'saved {WEIGHTS_FILE}')


# -------------------------------------------------- row segmentation + API

def segment_row_digits(bin_row):
    """Split a binarized digit row (white digits on black) into digit crops,
    left to right, by column projection."""
    rows, cols = bin_row.shape
    mask = bin_row > 128
    proj = mask.sum(axis=0)
    runs, start, prev = [], None, None
    for c in range(cols):
        if proj[c] > 0:
            if start is None:
                start = prev = c
            elif c - prev > 3:  # gap between digits
                runs.append((start, prev))
                start = c
            prev = c
    if start is not None:
        runs.append((start, prev))
    digits = []
    for s, e in runs:
        if e - s < 2:
            continue
        colz = mask[:, s:e + 1]
        ys = np.where(colz.any(axis=1))[0]
        if len(ys) < rows * 0.3:  # stray fragment, not a digit
            continue
        crop = colz[ys[0]:ys[-1] + 1, :]
        density = crop.mean()
        if density < 0.02 or density > 0.95:
            continue
        digits.append(_letterbox(crop))
    return digits


def _letterbox(mask):
    """Fit a digit crop (aspect preserved) into the (H, W) net input."""
    h, w = mask.shape
    scale = min(18.0 / max(1, w), 30.0 / max(1, h))
    nw, nh = max(2, int(round(w * scale))), max(2, int(round(h * scale)))
    img = cv2.resize((mask * 255).astype(np.uint8), (nw, nh),
                     interpolation=cv2.INTER_AREA)
    canvas = np.zeros((H, W), np.float32)
    x0, y0 = (W - nw) // 2, (H - nh) // 2
    canvas[y0:y0 + nh, x0:x0 + nw] = img.astype(np.float32) / 255.0
    return canvas


class DigitCNN:
    """Row-level reader: segment digits, classify each with the net."""

    def __init__(self, weights=WEIGHTS_FILE):
        self.net = DigitNet.load(weights)

    def read_number(self, bin_row, min_digits=2, max_digits=4):
        crops = segment_row_digits(bin_row)
        if not (min_digits <= len(crops) <= max_digits):
            return None, 0.0
        x = np.stack(crops)[:, None].astype(np.float32)
        digits, confs = self.net.predict(x)
        for i, (crop, d) in enumerate(zip(crops, digits)):
            # 1 vs 7 differ only by the top bar (segment a); a slanted or
            # faint-bar pipeline digit flips either way, so check it directly
            mask = crop > 0.5
            top = mask[:max(2, mask.shape[0] // 5), :]
            span = top.any(axis=0).sum()
            if d == 7 and span < 0.5 * mask.shape[1]:
                digits[i] = 1
                confs[i] = 1.0
            elif d == 1 and span >= 0.5 * mask.shape[1]:
                digits[i] = 7
                confs[i] = 1.0
        return int(''.join(map(str, digits.tolist()))), float(confs.mean())


if __name__ == '__main__':
    if not os.path.exists(WEIGHTS_FILE):
        train()
    net = DigitNet.load(WEIGHTS_FILE)
    x, y = make_dataset(2000, seed=9)
    digits, probs = net.predict(x)
    acc = float((digits == y).mean())
    print(f'digit CNN self-check: holdout accuracy {acc:.3f}')
    assert acc > 0.95