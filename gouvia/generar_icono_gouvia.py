"""
Genera el icono de la edicion Gouvia SA (icon_gouvia.ico).

Diseno: cuadrado redondeado blanco con el isotipo de Gouvia (las tres
figuras, sin el texto) y una franja tricolor turquesa/azul/naranja abajo.
Ejecutar desde la carpeta del proyecto:  python gouvia/generar_icono_gouvia.py
"""
import os
from PIL import Image, ImageDraw

TEAL = (27, 163, 148)
BLUE = (32, 128, 176)
ORANGE = (240, 144, 64)
S = 256

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    logo = Image.open(os.path.join(HERE, "gouvia_logo.png")).convert("RGBA")

    # recortar solo las figuras (quitar el texto "GOUVIA S.A." de abajo)
    mark = logo.crop((0, 0, logo.width, int(logo.height * 0.72)))
    bbox = mark.getbbox()
    mark = mark.crop(bbox)

    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # fondo: cuadrado redondeado blanco con borde sutil
    d.rounded_rectangle([6, 6, S - 6, S - 6], radius=52, fill=(255, 255, 255, 255),
                        outline=(225, 232, 230, 255), width=3)

    # franja tricolor inferior (redondeada)
    band_y0, band_y1 = S - 64, S - 34
    band_x0, band_x1 = 46, S - 46
    third = (band_x1 - band_x0) // 3
    d.rounded_rectangle([band_x0, band_y0, band_x0 + third, band_y1],
                        radius=10, fill=TEAL)
    d.rectangle([band_x0 + third - 10, band_y0, band_x0 + third, band_y1], fill=TEAL)
    d.rectangle([band_x0 + third, band_y0, band_x0 + 2 * third, band_y1], fill=BLUE)
    d.rounded_rectangle([band_x0 + 2 * third, band_y0, band_x1, band_y1],
                        radius=10, fill=ORANGE)
    d.rectangle([band_x0 + 2 * third, band_y0, band_x0 + 2 * third + 10, band_y1],
                fill=ORANGE)

    # isotipo centrado en la zona superior
    max_w, max_h = int(S * 0.62), int(S * 0.50)
    ratio = min(max_w / mark.width, max_h / mark.height)
    mark_r = mark.resize((int(mark.width * ratio), int(mark.height * ratio)),
                         Image.LANCZOS)
    mx = (S - mark_r.width) // 2
    my = 36 + (max_h - mark_r.height) // 2
    img.paste(mark_r, (mx, my), mark_r)

    out = os.path.join(HERE, "icon_gouvia.ico")
    img.save(out, format="ICO",
             sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    img.save(os.path.join(HERE, "icon_gouvia.png"), format="PNG")
    print("Icono Gouvia generado:", out)


if __name__ == "__main__":
    main()
