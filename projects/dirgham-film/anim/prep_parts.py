"""Cut the character cut-outs into animatable parts -> anim/parts/*.png + parts.json (pivots in part coords)."""
import json
import numpy as np
from PIL import Image
from pathlib import Path

A = Path(__file__).parent; OUT = A / "parts"; OUT.mkdir(exist_ok=True)
meta = {}

def save(name, arr, origin, pivot=None):
    """arr: RGBA uint8 full-frame layer; crop to alpha bbox, store pivot relative to the crop."""
    a = arr[..., 3]; ys, xs = np.nonzero(a > 8)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    Image.fromarray(arr[y0:y1, x0:x1]).save(OUT / f"{name}.png")
    m = {"x": int(x0 - origin[0]), "y": int(y0 - origin[1]), "w": int(x1 - x0), "h": int(y1 - y0)}
    if pivot: m["px"], m["py"] = int(pivot[0] - x0), int(pivot[1] - y0)
    meta[name] = m

def ramp(n, lo, hi):          # 0 below lo, 1 above hi, linear between (soft seams)
    return np.clip((np.arange(n) - lo) / max(hi - lo, 1), 0, 1)

def masked(img, mask):
    out = img.copy(); out[..., 3] = (out[..., 3] * mask).astype(np.uint8); return out

# --- lion (sB, standing, facing right). Character origin = feet centre.
from scipy import ndimage
SB = np.array(Image.open(A / "cut/sB_cut.png"))
lab, n = ndimage.label(ndimage.binary_dilation(SB[..., 3] > 40, iterations=3))
sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
big = np.argsort(sizes)[::-1][:2] + 1                                     # the two characters
cx = [np.nonzero(lab == k)[1].mean() for k in big]
lion_k, snake_k = (big[0], big[1]) if cx[0] < cx[1] else (big[1], big[0])
L = SB.copy(); L[lab != lion_k] = 0
H, Wd = L.shape[:2]; yy = ramp(H, 0, 1)[:, None]; xx = np.arange(Wd)[None, :]
feet = (600, 1005)
tail = (xx < 305) * (np.arange(H)[:, None] < 745); save("lion_tail", masked(L, tail), feet, (312, 718))
not_tail = 1 - tail
legs_zone = ramp(H, 755, 790)[:, None]                                     # soft top edge of the paws layer
pairA = ((xx < 420) | (xx > 700)) * 1.0
body = (np.arange(H)[:, None] < 790)                                       # body stays opaque under the legs' soft edge
save("lion_body", masked(L, not_tail * body), feet)
save("lion_legsA", masked(L, not_tail * legs_zone * pairA), feet)
save("lion_legsB", masked(L, not_tail * legs_zone * (1 - pairA)), feet)
head = (1 - ramp(H, 520, 575))[:, None] * (xx > 380)
save("lion_head", masked(L, head), feet, (727, 575))

# --- snake (sB right part). Origin = bottom-centre of the coil.
S = SB.copy(); S[lab != snake_k] = 0
ys, xs = np.nonzero(S[..., 3] > 8)
save("snake", S, (int((xs.min() + xs.max()) / 2), int(ys.max())))

# --- roaring lion (sD left) and cheering lion (sA, rock removed)
def biggest(R, which="left"):
    """Keep one character: of the two largest shapes, the left or the right one."""
    # characters that touch only through soft edges: label the solid cores, then give each pixel to the nearest core
    core = ndimage.binary_erosion(R[..., 3] > 200, iterations=4)
    lab, n = ndimage.label(core)
    sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
    order = np.argsort(sizes)[::-1]
    big = [order[0] + 1] + [k + 1 for k in order[1:2] if sizes[k] > 0.05 * sizes[order[0]]]  # 2nd only if a real character
    big.sort(key=lambda k: np.nonzero(lab == k)[1].mean())
    keep = big[0] if which == "left" or len(big) == 1 else big[-1]
    _, (iy, ix) = ndimage.distance_transform_edt(~np.isin(lab, big), return_indices=True)
    owner = lab[iy, ix]
    R = R.copy(); R[owner != keep] = 0
    a = R[..., 3].astype(float); R[..., 3] = np.clip((a - 50) * 255 / 205, 0, 255).astype(np.uint8)  # drop faint halo
    return R

for src, name, ycut in [("sD", "lion_roar", None), ("sA", "lion_cheer", 905)]:
    R = np.array(Image.open(A / f"cut/{src}_cut.png"))
    if ycut: R[ycut:] = 0
    R = biggest(R)
    ys, xs = np.nonzero(R[..., 3] > 128)
    save(name, R, (int(np.median(xs)), int(ys.max())))

json.dump(meta, open(OUT / "parts.json", "w"), indent=1)
print(json.dumps(meta))
