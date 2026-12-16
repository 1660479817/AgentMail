#!/usr/bin/env python3
"""Rebuild hero-mail assets → single light-blue envelope (no stack, no center seal).

Source: /tmp/am-*-raw.webp (agentmail.to) or owner-console/.../_orange_backup.
Preserves flap/lid alpha; card alpha is edited to drop the rear stack sheets.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "owner-console/src/assets/hero-mail"
BAK = SRC / "_orange_backup"

DST = np.array([240.0, 238.0, 233.0], dtype=np.float32)  # cream paper #F0EEE9
SRC_PAPER = np.array([255.0, 102.0, 0.0], dtype=np.float32)
SRC_LUM = float(0.299 * SRC_PAPER[0] + 0.587 * SRC_PAPER[1] + 0.114 * SRC_PAPER[2])


def lum(rgb: np.ndarray) -> np.ndarray:
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


def is_orange(r, g, b, a) -> np.ndarray:
    return (a > 40) & (r > 180) & (g < 160) & (b < 80) & (r > g + 40) & (r > b + 80)


def recolor(rgba: np.ndarray, brighten: float = 1.0) -> np.ndarray:
    out = rgba.astype(np.float32).copy()
    rgb, a = out[..., :3], out[..., 3]
    opaque = a > 8
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    warm = opaque & (r > b + 5) & (r > 20)
    cream = (
        opaque
        & (r > 145)
        & (g > 130)
        & (b > 95)
        & ((r - b) < 110)
        & ((r - g) < 60)
    )
    cool = opaque & (b > r + 3) & (b > 90) & ~warm
    mask = warm | cream | cool
    L = lum(rgb)
    rel = np.clip(L / (SRC_LUM + 1e-6), 0.2, 1.5)
    mapped = rgb.copy()
    for c in range(3):
        mapped[..., c] = np.where(mask, np.clip(DST[c] * rel * brighten, 0, 255), mapped[..., c])
    blur = np.asarray(
        Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(1.0)
        )
    ).astype(np.float32)[..., :3]
    mapped = np.clip(mapped + (rgb - blur) * 0.7, 0, 255)
    out[..., :3] = np.where(mask[..., None], mapped, rgb)
    return np.clip(out, 0, 255).astype(np.uint8)


def cut_stack(rgba: np.ndarray) -> np.ndarray:
    out = rgba.copy()
    h, w = out.shape[:2]
    r = out[..., 0].astype(np.int16)
    g = out[..., 1].astype(np.int16)
    b = out[..., 2].astype(np.int16)
    a = out[..., 3]
    orange = is_orange(r, g, b, a)
    ys = np.where(orange[:, w // 2])[0]
    front_bottom = int(ys.max()) if len(ys) else 578
    print(f"  front_bottom={front_bottom}")
    yy = np.arange(h)[:, None]
    below = yy > front_bottom
    kill = below & (a > 0) & ~orange
    cream = (a > 40) & (r > 145) & (g > 130) & (b > 95) & ((r - b) < 100) & ((r - g) < 55)
    cool = (a > 40) & (b > r + 5) & (b > 120) & (g > 140)
    kill |= (yy > front_bottom - 6) & (cream | cool)
    out[kill, 3] = 0
    return out


def remove_circle(rgba: np.ndarray) -> np.ndarray:
    """Wipe the wax-seal ghost with a full-width horizontal band (no circular patch).

    Circular fills leave a disc-shaped texture scar. Instead, sample a clean left
    donor strip and retile its row color + grain across the whole paper width so
    center and sides stay indistinguishable.
    """
    try:
        import cv2  # type: ignore
    except ImportError as e:  # pragma: no cover
        raise SystemExit("rebuild-hero-mail-assets requires opencv-python (cv2)") from e

    out = rgba.astype(np.float32).copy()
    h, w = out.shape[:2]
    cx = w // 2
    Lf = lum(out[..., :3])
    best_y, best = None, -1.0
    for y in range(130, 250):
        if out[y, cx, 3] < 200:
            continue
        sc = float(((Lf[y - 3, 100:200] + Lf[y + 3, 100:200]) / 2 - Lf[y, 100:200]).mean())
        if sc > best:
            best, best_y = sc, y
    cy = best_y if best_y is not None else int(h * 0.23)
    print(f"  seal band wipe @ seam y={cy}")

    band_y0, band_y1 = cy - 72, cy + 72
    dx0, dx1 = 120, 280
    donor = out[band_y0:band_y1, dx0:dx1, :3].copy()
    donor_base = cv2.GaussianBlur(donor, (61, 1), 0)
    donor_grain = donor - donor_base
    row_color = donor_base.mean(axis=1, keepdims=True)

    xs = np.where(out[cy, :, 3] > 200)[0]
    xa, xb = int(xs.min()) + 10, int(xs.max()) - 10
    bh, bw = band_y1 - band_y0, xb - xa
    gw = donor_grain.shape[1]
    reps = int(np.ceil(bw / gw)) + 2
    g1 = np.concatenate([donor_grain] * reps, axis=1)[:, :bw]
    g2 = np.concatenate([np.roll(donor_grain, gw // 3, axis=1)] * reps, axis=1)[:, :bw]
    mix = (np.sin(np.linspace(0, 7 * np.pi, bw)) ** 2).astype(np.float32)[None, :, None]
    fill = row_color + g1 * (1 - mix) + g2 * mix

    mask = np.ones((bh, bw), dtype=np.float32)
    vf, hf = 18, 40
    mask[:vf, :] *= np.linspace(0, 1, vf)[:, None]
    mask[-vf:, :] *= np.linspace(1, 0, vf)[:, None]
    mask[:, :hf] *= np.linspace(0, 1, hf)
    mask[:, -hf:] *= np.linspace(1, 0, hf)
    mask *= (out[band_y0:band_y1, xa:xb, 3] > 180).astype(np.float32)

    for c in range(3):
        out[band_y0:band_y1, xa:xb, c] = (
            out[band_y0:band_y1, xa:xb, c] * (1 - mask)
            + np.clip(fill[..., c], 0, 255) * mask
        )
    return np.clip(out, 0, 255).astype(np.uint8)


def soften_wax(rgba: np.ndarray) -> np.ndarray:
    out = rgba.astype(np.float32).copy()
    h, w = out.shape[:2]
    r, g, b, a = out[..., 0], out[..., 1], out[..., 2], out[..., 3]
    ys = np.arange(h)[:, None]
    xs = np.arange(w)[None, :]
    seal = (
        (a > 200)
        & (xs >= 480)
        & (xs <= 610)
        & (ys >= 150)
        & (ys <= 227)
        & (r > 120)
        & (g < 110)
        & (b < 80)
    )
    if seal.sum() < 15:
        return rgba
    for y in range(h):
        if not seal[y].any():
            continue
        on = np.where(seal[y])[0]
        x0, x1 = int(on.min()), int(on.max())
        left = out[y, max(0, x0 - 30) : x0]
        right = out[y, x1 + 1 : min(w, x1 + 31)]
        Lpix = left[left[:, 3] > 200][:, :3]
        Rpix = right[right[:, 3] > 200][:, :3]
        if len(Lpix) == 0 and len(Rpix) == 0:
            continue
        L = Lpix.mean(0) if len(Lpix) else Rpix.mean(0)
        R = Rpix.mean(0) if len(Rpix) else L
        span = x1 - x0 + 1
        t = np.linspace(0, 1, span)[:, None]
        fill = np.clip(L * (1 - t) + R * t, 0, 255)
        opaque = out[y, x0 : x1 + 1, 3] > 200
        src = out[y, x0 : x1 + 1, :3]
        src[opaque] = src[opaque] * 0.05 + fill[opaque] * 0.95
        out[y, x0 : x1 + 1, :3] = src
    return np.clip(out, 0, 255).astype(np.uint8)


def fix_br_corner(rgba: np.ndarray, radius: int | None = None) -> np.ndarray:
    """Rebuild BOTH bottom corners as matching quarter-disks.

    Keeps the established short front-sheet bottom (do NOT stretch back to the
    orange stack's lower edge — that breaks toggle/stamp % layout). Only heals
    chewed BR fringe from cut_stack / text-heal.
    """
    out = rgba.astype(np.float32).copy()
    h, w = out.shape[:2]
    mid0, mid1 = int(h * 0.38), int(h * 0.55)
    rights = [
        int(np.where(out[y, :, 3] > 100)[0].max())
        for y in range(mid0, mid1)
        if (out[y, :, 3] > 100).sum() > 900
    ]
    lefts = [
        int(np.where(out[y, :, 3] > 100)[0].min())
        for y in range(mid0, mid1)
        if (out[y, :, 3] > 100).sum() > 900
    ]
    if not rights or not lefts:
        return rgba
    right_ref = int(np.median(rights))
    left_ref = int(np.median(lefts))
    bottom = max(y for y in range(h) if (out[y, :, 3] > 100).sum() > 900)

    if radius is None:
        r_est = []
        for yy in range(max(0, bottom - 25), bottom + 1):
            xs = np.where(out[yy, :, 3] > 100)[0]
            if not len(xs):
                continue
            li = int(xs.min()) - left_ref
            dy = bottom - yy
            if li > 0 and dy > 0:
                r_est.append((li * li + dy * dy) / (2.0 * li))
        radius = int(round(float(np.median(r_est)))) if r_est else 16
    r = max(16, min(20, int(radius)))
    cx_r, cy = right_ref - r, bottom - r
    cx_l = left_ref + r
    print(f"  corner fix L={left_ref} R={right_ref} bottom={bottom} r={r}")

    def sample_base(x0: int, x1: int, y0: int, y1: int) -> np.ndarray:
        patch = out[y0:y1, x0:x1]
        sm = patch[:, :, 3] > 200
        return patch[sm][:, :3].mean(0) if sm.any() else DST.copy()

    base_br = sample_base(right_ref - 160, right_ref - 60, bottom - 90, bottom - 40)
    base_bl = sample_base(left_ref + 60, left_ref + 160, bottom - 90, bottom - 40)
    rng = np.random.default_rng(91)

    out[bottom + 1 :, :, 3] = 0
    out[:, right_ref + 1 :, 3] = 0
    out[cy:, :left_ref, 3] = 0
    out[cy : bottom + 1, cx_r : right_ref + 1] = 0
    out[cy : bottom + 1, left_ref : cx_l + 1] = 0

    for yy in range(cy, bottom + 1):
        for xx in range(cx_l + 1, cx_r):
            out[yy, xx, :3] = np.clip(base_br + rng.normal(0, 1.0, 3), 0, 255)
            out[yy, xx, 3] = 255

    def fill_quarter(cx: int, x_lo: int, x_hi: int, base: np.ndarray, rightward: bool) -> None:
        for yy in range(cy, bottom + 1):
            for xx in range(x_lo, x_hi):
                dist = float(np.hypot(xx - cx, yy - cy))
                if dist <= r - 0.5:
                    cov = 1.0
                elif dist <= r + 0.5:
                    cov = (r + 0.5 - dist) / 1.0
                else:
                    continue
                if rightward and not (xx >= cx and yy >= cy):
                    continue
                if (not rightward) and not (xx <= cx and yy >= cy):
                    continue
                if xx < left_ref or xx > right_ref or yy > bottom:
                    continue
                out[yy, xx, :3] = np.clip(base + rng.normal(0, 1.0, 3), 0, 255)
                out[yy, xx, 3] = 255.0 * cov

    fill_quarter(cx_r, cx_r, right_ref + 1, base_br, True)
    fill_quarter(cx_l, left_ref, cx_l + 1, base_bl, False)

    # Floor-clamp so the corner foot cannot protrude past the true circle.
    for yy in range(cy, bottom + 1):
        dy = yy - cy
        half = float(np.sqrt(max(0.0, r * r - dy * dy)))
        max_r = int(np.floor(cx_r + half))
        min_l = int(np.ceil(cx_l - half))
        if max_r + 1 <= right_ref:
            out[yy, max_r + 1 : right_ref + 1, 3] = 0
        if min_l - 1 >= left_ref:
            out[yy, left_ref:min_l, 3] = 0
    out[bottom, right_ref - r + 1 : right_ref + 1, 3] = 0
    out[bottom, left_ref : left_ref + r, 3] = 0

    for yy in range(bottom - 50, h):
        a = out[yy, :, 3]
        runs = []
        i = 0
        while i < w:
            if a[i] > 40:
                j = i
                while j < w and a[j] > 40:
                    j += 1
                runs.append((i, j - 1))
                i = j
            else:
                i += 1
        if len(runs) <= 1:
            continue
        main = max(runs, key=lambda t: (t[1] - t[0], -t[0]))
        for s, e in runs:
            if (s, e) != main:
                out[yy, s : e + 1, 3] = 0

    return np.clip(out, 0, 255).astype(np.uint8)


def clear_baked_stamp(rgba: np.ndarray) -> np.ndarray:
    """Remove orange-source 'EMAIL FOR AI AGENTS' ink after recolor (CSS stamp replaces it)."""
    out = rgba.astype(np.float32).copy()
    h, w = out.shape[:2]
    L = lum(out[..., :3])
    a = out[..., 3]
    yy = np.arange(h)[:, None]
    xx = np.arange(w)[None, :]
    bottom = max((y for y in range(h) if (a[y] > 100).sum() > 900), default=int(h * 0.8))
    blur = np.asarray(
        Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(2.5)
        )
    ).astype(np.float32)
    Lb = lum(blur[..., :3])
    # Stamp sits near the lower-right of the front sheet (not raw image height).
    ink = (
        (a > 180)
        & (yy > bottom - 90)
        & (yy <= bottom)
        & (xx > int(w * 0.55))
        & ((Lb - L) > 8)
        & (L < 165)
    )
    if ink.sum() < 30:
        print("  baked stamp: none")
        return rgba
    print(f"  baked stamp: clearing {int(ink.sum())} px")
    rng = np.random.default_rng(23)
    for y in range(h):
        if not ink[y].any():
            continue
        xs = np.where(ink[y])[0]
        x0 = int(xs.min())
        donor_xs = np.where((a[y] > 200) & (xx[0] < x0 - 20) & (xx[0] > x0 - 180) & (L[y] > 150))[0]
        if len(donor_xs) < 8:
            donor_xs = np.where((a[y] > 200) & (L[y] > 150) & (xx[0] < w * 0.55))[0]
        if len(donor_xs) < 4:
            continue
        mid = len(donor_xs) // 2
        base = out[y, donor_xs[max(0, mid - 5) : mid + 5], :3].mean(0)
        for x in xs:
            out[y, x, :3] = np.clip(base + rng.normal(0, 1.15, 3), 0, 255)
    return np.clip(out, 0, 255).astype(np.uint8)


def match_lid_to_card(lid: np.ndarray, card: np.ndarray) -> np.ndarray:
    out = lid.astype(np.float32).copy()
    h, w = card.shape[:2]
    sample = card[int(h * 0.45) : int(h * 0.65), int(w * 0.3) : int(w * 0.7)]
    sm = sample[..., 3] > 200
    mean = sample[sm][:, :3].mean(0) if sm.sum() else DST
    lo = out[..., 3] > 200
    if not lo.any():
        return lid
    lid_mean = out[lo][:, :3].mean(0)
    out[lo, :3] = np.clip(out[lo, :3] + (mean - lid_mean) * 0.85, 0, 255)
    return np.clip(out, 0, 255).astype(np.uint8)


def load_source(name: str) -> np.ndarray:
    for p in (Path(f"/tmp/am-{name}-raw.webp"), BAK / f"{name}.png", BAK / f"{name}.webp"):
        if p.exists():
            print(f"  source {name}: {p}")
            return np.asarray(Image.open(p).convert("RGBA"))
    raise SystemExit(f"missing source for {name}")


def main() -> None:
    SRC.mkdir(parents=True, exist_ok=True)
    np.random.seed(21)

    card_src = load_source("card")
    flap_src = load_source("flap")
    lid_src = load_source("lid")

    card = cut_stack(card_src)
    card = remove_circle(card)
    card = recolor(card, 1.0)
    card = clear_baked_stamp(card)
    card = fix_br_corner(card)

    flap = recolor(soften_wax(flap_src), 1.0)
    flap = np.concatenate([flap[..., :3], flap_src[..., 3:4]], axis=-1)

    lid = recolor(lid_src, 0.95)
    lid = match_lid_to_card(lid, card)
    lid = np.concatenate([lid[..., :3], lid_src[..., 3:4]], axis=-1)

    for arr, name in [(card, "card"), (flap, "flap"), (lid, "lid")]:
        im = Image.fromarray(arr)
        im.save(SRC / f"{name}.png")
        im.save(SRC / f"{name}.webp", "WEBP", quality=95)
        print("wrote", name, "mean RGB", arr[..., :3].mean(axis=(0, 1)).round(1))


if __name__ == "__main__":
    main()
