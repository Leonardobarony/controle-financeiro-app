"""Gera instalador/icone.ico (quadrado azul-marinho com "R$")."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

AQUI = Path(__file__).resolve().parent


def desenhar(tam: int) -> Image.Image:
    img = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = max(2, tam // 5)
    d.rounded_rectangle([0, 0, tam - 1, tam - 1], radius=r, fill=(20, 40, 68, 255))  # --marinho-800 do app.css
    try:
        fonte = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", int(tam * 0.46))
    except OSError:
        fonte = ImageFont.load_default()
    texto = "R$"
    caixa = d.textbbox((0, 0), texto, font=fonte)
    w, h = caixa[2] - caixa[0], caixa[3] - caixa[1]
    d.text(((tam - w) / 2 - caixa[0], (tam - h) / 2 - caixa[1]), texto, font=fonte, fill=(255, 255, 255, 255))
    return img


if __name__ == "__main__":
    base = desenhar(256)
    base.save(AQUI / "icone.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    base.save(AQUI / "icone.png")
    print("icone.ico gerado")
