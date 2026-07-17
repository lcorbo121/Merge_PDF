"""
Genera icon.ico (icono de la aplicacion) con varios tamanos.
Diseno: cuadrado redondeado verde navy + dos paginas que se unen + flecha.
Ejecutar:  python generar_icono.py
"""
import os
from PIL import Image, ImageDraw

NAVY = (15, 95, 67)        # #0f5f43  verde navy
NAVY_DARK = (10, 71, 50)   # #0a4732
WHITE = (255, 255, 255)
PAGE_LINE = (200, 208, 204)

S = 256  # lienzo base


def rounded_rect(draw, box, radius, fill):
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def make_base() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # fondo redondeado con un borde inferior mas oscuro (efecto sutil)
    rounded_rect(d, [6, 6, S - 6, S - 6], radius=52, fill=NAVY_DARK)
    rounded_rect(d, [6, 6, S - 6, S - 14], radius=52, fill=NAVY)

    # --- dos paginas que se unen -----------------------------------------
    # pagina izquierda (ligeramente rotada) y derecha, convergiendo
    def page(cx, cy, w, h, corner=22):
        left = cx - w // 2
        top = cy - h // 2
        right = cx + w // 2
        bottom = cy + h // 2
        # cuerpo con esquina doblada
        poly = [
            (left, top), (right - corner, top), (right, top + corner),
            (right, bottom), (left, bottom),
        ]
        d.polygon(poly, fill=WHITE)
        # esquina doblada
        d.polygon(
            [(right - corner, top), (right, top + corner),
             (right - corner, top + corner)],
            fill=PAGE_LINE,
        )
        # lineas de texto
        for i in range(3):
            ly = top + 34 + i * 22
            d.line([(left + 20, ly), (right - 22, ly)], fill=PAGE_LINE, width=6)

    page(96, 96, 104, 128)
    page(150, 120, 104, 128)

    # --- flecha de union hacia abajo -------------------------------------
    ax, ay = 128, 176
    d.line([(ax, ay - 6), (ax, ay + 34)], fill=WHITE, width=16)
    d.polygon(
        [(ax - 26, ay + 26), (ax + 26, ay + 26), (ax, ay + 58)],
        fill=WHITE,
    )
    return img


def main():
    base = make_base()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    base.save(out, format="ICO", sizes=sizes)
    # tambien un PNG util para vistas/tiendas
    base.save(os.path.join(os.path.dirname(out), "icon.png"), format="PNG")
    print("Icono generado:", out)


if __name__ == "__main__":
    main()
