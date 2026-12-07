"""Optimized reduced-strength error diffusion for e-paper artwork."""

import numpy as np
from PIL import Image

import math

DEFAULT_DIFFUSION_STRENGTH = 0.35

SEVEN_COLOR_INKS = (
    (0, 0, 0),
    (255, 255, 255),
    (255, 255, 0),
    (255, 0, 0),
    (0, 0, 255),
    (0, 255, 0),
    (255, 128, 0),
)



RGB_VALUES = tuple(i / 255 for i in range(256))

ORANGE = 128 / 255
ORANGE_BIAS = 1 + ORANGE * ORANGE
ORANGE_LOWER = ORANGE / 2
ORANGE_UPPER = (1 + ORANGE) / 2


def _direct_mapping(image, palette):
    """Vectorized nearest-ink mapping without error diffusion."""
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    height, width = rgb.shape[:2]

    pixels = rgb.reshape(-1, 3)
    colors = np.asarray(palette, dtype=np.uint8)
    inks = colors.astype(np.float32) / 255

    output = np.empty_like(pixels)

    # Bound temporary memory usage for larger displays.
    batch_size = 16384

    for start in range(0, len(pixels), batch_size):
        end = min(start + batch_size, len(pixels))

        batch = pixels[start:end].astype(np.float32) / 255

        distances = np.sum(
            (batch[:, None, :] - inks[None, :, :]) ** 2,
            axis=2,
        )

        output[start:end] = colors[
            np.argmin(distances, axis=1)
        ]

    return Image.fromarray(
        output.reshape(height, width, 3)
    )


def controlled_diffusion(
    image,
    strength=DEFAULT_DIFFUSION_STRENGTH,
    *,
    palette=SEVEN_COLOR_INKS,
):
    if not math.isfinite(strength) or not 0 <= strength <= 1:
        raise ValueError("Diffusion strength must be between 0 and 1")

    colors = np.asarray(palette, dtype=np.float32)

    if (
        colors.ndim != 2
        or colors.shape[1] != 3
        or not 1 <= len(colors) <= 256
        or not np.isfinite(colors).all()
        or np.any(colors < 0)
        or np.any(colors > 255)
        or np.any(colors != np.floor(colors))
    ):
        raise ValueError("Invalid RGB palette")

    palette = tuple(
        tuple(int(channel) for channel in color)
        for color in colors
    )

    if strength == 0:
        return _direct_mapping(image, palette)

    image = image.convert("RGB")
    width, height = image.size

    source = image.tobytes()
    output = bytearray(len(source))


    inks = tuple(
        (RGB_VALUES[r], RGB_VALUES[g], RGB_VALUES[b])
        for r, g, b in palette
    )

    output_colors = tuple(bytes(color) for color in palette)

    specialized = palette == SEVEN_COLOR_INKS

    w8 = strength / 4
    w4 = strength / 8
    w2 = strength / 16

    stride = (width + 4) * 3
    current = [0.0] * stride
    following = [0.0] * stride

    for y in range(height):
        direction = 1 if y % 2 == 0 else -1
        columns = (
            range(width)
            if direction == 1
            else range(width - 1, -1, -1)
        )

        step = direction * 3
        row_offset = y * width * 3

        for x in columns:
            i = row_offset + x * 3
            j = (x + 2) * 3

            r = RGB_VALUES[source[i]] + current[j]
            g = RGB_VALUES[source[i+1]] + current[j+1]
            b = RGB_VALUES[source[i+2]] + current[j+2]

            r = 0.0 if r < 0 else 1.0 if r > 1 else r
            g = 0.0 if g < 0 else 1.0 if g > 1 else g
            b = 0.0 if b < 0 else 1.0 if b > 1 else b

            if specialized:
                # Best candidate without a red component.
                if b >= g:
                    if b > 0.5:
                        best = 4
                        score = 2*b - 1
                    else:
                        best = 0
                        score = 0.0
                else:
                    if g > 0.5:
                        best = 5
                        score = 2*g - 1
                    else:
                        best = 0
                        score = 0.0

                # Best candidate with red and no blue.
                rr = 2*r

                if g <= ORANGE_LOWER:
                    candidate = rr - 1
                    red_best = 3
                elif g < ORANGE_UPPER:
                    candidate = rr + 2*g*ORANGE - ORANGE_BIAS
                    red_best = 6
                else:
                    candidate = rr + 2*g - 2
                    red_best = 2

                if candidate > score or (
                    candidate == score and red_best < best
                ):
                    best, score = red_best, candidate

                # White is the remaining candidate.
                candidate = rr + 2*g + 2*b - 3

                if candidate > score or (
                    candidate == score and 1 < best
                ):
                    best = 1

            else:
                # Preserve V1's generic distance calculation.
                best = 0
                distance = float("inf")

                for k, (pr, pg, pb) in enumerate(inks):
                    dr = r - pr
                    dg = g - pg
                    db = b - pb

                    candidate = dr*dr + dg*dg + db*db

                    if candidate < distance:
                        best, distance = k, candidate

            output[i:i+3] = output_colors[best]

            pr, pg, pb = inks[best]

            er = r - pr
            eg = g - pg
            eb = b - pb

            r8, g8, b8 = er*w8, eg*w8, eb*w8
            r4, g4, b4 = er*w4, eg*w4, eb*w4
            r2, g2, b2 = er*w2, eg*w2, eb*w2

            p = j + step
            current[p] += r8
            current[p+1] += g8
            current[p+2] += b8

            p = j + 2*step
            current[p] += r4
            current[p+1] += g4
            current[p+2] += b4

            p = j - 6
            following[p] += r2
            following[p+1] += g2
            following[p+2] += b2

            p = j - 3
            following[p] += r4
            following[p+1] += g4
            following[p+2] += b4

            following[j] += r8
            following[j+1] += g8
            following[j+2] += b8

            p = j + 3
            following[p] += r4
            following[p+1] += g4
            following[p+2] += b4

            p = j + 6
            following[p] += r2
            following[p+1] += g2
            following[p+2] += b2

        current = following
        following = [0.0] * stride

    return Image.frombytes(
        "RGB", (width, height), bytes(output)
    )
