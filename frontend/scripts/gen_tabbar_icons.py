"""生成微信小程序 tabBar 图标（81x81 PNG，透明底，线条风）。
依据 ui-ux-pro-max：不用 emoji 当图标，统一线性几何图标。
运行：python scripts/gen_tabbar_icons.py
"""
import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "static", "tabbar")
SIZE = 81
SCALE = 4
W = SIZE * SCALE
LW = 6 * SCALE  # 线宽

NORMAL = (107, 114, 128, 255)   # #6B7280 未选中态，与 pages.json tabBar.color 一致
ACTIVE = (79, 70, 229, 255)     # #4F46E5 选中态，与 pages.json tabBar.selectedColor 一致


def s(v):
    return int(v * SCALE)


def draw_home(d, color):
    # 屋顶 + 房身轮廓
    pts = [(40, 11), (71, 38), (63, 38), (63, 69), (50, 69), (50, 50), (30, 50), (30, 69), (17, 69), (17, 38), (9, 38)]
    d.line([(s(x), s(y)) for x, y in pts] + [(s(40), s(11))], fill=color, width=LW, joint="curve")


def draw_review(d, color):
    # 时钟：圆 + 指针
    d.ellipse([s(12), s(12), s(69), s(69)], outline=color, width=LW)
    d.line([(s(40), s(40)), (s(40), s(23))], fill=color, width=LW)
    d.line([(s(40), s(40)), (s(54), s(46))], fill=color, width=LW)


def draw_mistakes(d, color):
    # 旗帜 + 底座横线
    d.line([(s(26), s(12)), (s(26), s(69))], fill=color, width=LW)
    d.polygon([(s(26), s(14)), (s(63), s(26)), (s(26), s(40))], outline=color, width=LW)


def draw_profile(d, color):
    # 头像圆 + 肩膀弧
    d.ellipse([s(27), s(12), s(54), s(39)], outline=color, width=LW)
    d.arc([s(16), s(44), s(65), s(84)], start=200, end=340, fill=color, width=LW)


ICONS = {
    "home": draw_home,
    "review": draw_review,
    "mistakes": draw_mistakes,
    "profile": draw_profile,
}


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, fn in ICONS.items():
        for suffix, color in (("", NORMAL), ("-active", ACTIVE)):
            big = Image.new("RGBA", (W, W), (0, 0, 0, 0))
            d = ImageDraw.Draw(big)
            fn(d, color)
            small = big.resize((SIZE, SIZE), Image.LANCZOS)
            path = os.path.join(OUT, f"{name}{suffix}.png")
            small.save(path, "PNG")
            print("生成", path, small.size)


if __name__ == "__main__":
    main()
