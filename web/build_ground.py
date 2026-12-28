"""Draw tex/layout.png, the map of the roundabout that the 3D scene is built on.

R asphalt, G mown grass, B ploughed field, all black: rough grass. 240 m x 240 m, north is up, the centre
of the roundabout is in the middle. The shapes were traced from the drone images after the camera
had been fitted to the two circles of the roundabout (see data/NOTICE.md). Beyond about 60 m the
roads are drawn by hand, not measured.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SIZE_M, PX, SS = 240, 2048, 2
S = PX * SS / SIZE_M
img = Image.new("RGB", (PX * SS, PX * SS), (0, 0, 0))
draw = ImageDraw.Draw(img)
ROAD, LAWN, FIELD, ROUGH = (255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 0, 0)


def px(e, n):
    return ((e + SIZE_M / 2) * S, (SIZE_M / 2 - n) * S)


def poly(points, colour):
    draw.polygon([px(*p) for p in points], fill=colour)


def disc(radius, colour, e=0, n=0):
    draw.ellipse([*px(e - radius, n + radius), *px(e + radius, n - radius)], fill=colour)


def road(points, width, colour=ROAD):
    points = smooth(points)
    draw.line([px(*p) for p in points], fill=colour, width=round(width * S), joint="curve")
    for p in (points[0], points[-1]):
        disc(width / 2, colour, *p)


def smooth(p):
    """Catmull-Rom through the points."""
    if len(p) < 3:
        return p
    p = [p[0], *p, p[-1]]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for i in range(16):
            t = i / 16
            out.append(tuple(0.5 * (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t
                                    + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t**3) for k in (0, 1)))
    return [*out, p[-2]]


poly([(-120, 14), (-60, 6), (-36, 8), (-24, 15), (-14, 24), (-12, 60), (-16, 120), (-120, 120)], FIELD)
poly([(6, 24), (14, 17), (30, 14), (120, 34), (120, 120), (4, 120)], LAWN)
poly([(20, -12), (30, -1), (120, 14), (120, -60), (60, -100), (12, -34), (16, -20)], LAWN)
poly([(-22, -19), (-8, -20), (-3, -26), (-2, -60), (-60, -60), (-60, -28)], LAWN)
road([(-120, -18), (-70, -8), (-36, 3), (-20, 8)], 8.6)                    # west
road([(-120, -44), (-60, -24), (-30, -16.6), (-18, -13)], 6.2)            # south-west
road([(1, -21), (4, -30), (12, -50), (30, -84), (46, -120)], 12.5)        # south
road([(20, 11), (44, 14.5), (80, 24), (120, 36)], 6.4)                     # east, towards us
road([(20, 0), (34, 2.6), (60, 9.5), (90, 19), (120, 29)], 6.6)           # east, away
road([(1.5, 21), (-0.5, 32), (-3.5, 50), (-5, 80), (0, 120)], 4.6)        # north, two lanes
road([(-7.5, 20), (-6.6, 32), (-6.4, 50), (-7.5, 80), (-3, 120)], 4.2)
road([(-4, 44), (-6, 80), (-1.5, 120)], 5)
road([(-24, -13), (-27, 0)], 3)                                            # paved strip in the west
road([(-22, -21), (-8, -21.5), (-3, -28), (-1, -44)], 2.2)                # cycle paths
road([(14, -19), (12.5, -28), (20, -50), (36, -84)], 2.2)
poly([(18, -40), (18, -28), (50, -14), (120, 2), (120, -40), (50, -60)], ROAD)  # yard
poly([(8.6, 24.4), (8.4, 47), (18, 60), (38, 74), (28, 22.4)], ROAD)            # car park
disc(23.6, ROAD)
disc(11.23, LAWN)
road([(3.4, -23.4), (5.6, -23.2)], 1.5, LAWN)                              # islands
road([(3, -27.2), (6, -26.4)], 2.2, LAWN)
poly([(22.6, 2.6), (23, 7), (37, 8.4), (38, 7.4)], LAWN)
road([(-3, 26), (-3.2, 33)], 2, LAWN)
road([(-23.6, -8.6), (-24.4, -1)], 1.6, LAWN)

img = img.resize((PX, PX), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6))
img.save(Path(__file__).parent / "tex" / "layout.png", optimize=True)
