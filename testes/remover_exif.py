"""Remove os metadados (EXIF, XMP, perfil de cor, comentários) de arquivos JPEG, sem re-encodar a imagem.

Uso:
    python testes/remover_exif.py foto1.jpg foto2.jpg

Foi assim que as duas receitas reais do conjunto de teste ficaram sem GPS, modelo do celular e data da foto,
antes de entrar no repositório. Os pixels não mudam: só os segmentos de metadados são descartados.
Guarde uma cópia dos originais fora do repositório se precisar deles depois; a remoção não tem desfazer.
"""
import sys
from pathlib import Path

from PIL import Image, ImageChops


def remover_exif(origem: Path, destino: Path) -> tuple[int, int]:
    """Copia o JPEG de origem para destino sem os segmentos de metadados; devolve (bytes antes, bytes depois).

    Um JPEG é uma sequência de segmentos (marcador + tamanho + conteúdo) terminada pelo marcador SOS (FFDA),
    a partir do qual vêm os pixels. Os metadados vivem nos segmentos COM (FFFE) e APP1 a APP15 (EXIF e XMP em APP1,
    perfil de cor em APP2, IPTC em APP13); só o APP0 (JFIF) é mantido.
    """
    dados = origem.read_bytes()
    if dados[:2] != b"\xff\xd8":
        raise ValueError(f"{origem}: não é um JPEG")
    saida, i = bytearray(dados[:2]), 2
    while True:
        if dados[i] != 0xFF:
            raise ValueError(f"{origem}: arquivo JPEG com estrutura inesperada")
        marcador = dados[i + 1]
        if marcador == 0xDA:                        # início dos pixels: copia o resto inteiro
            saida += dados[i - 2:]
            break
        tamanho = int.from_bytes(dados[i + 2:i + 4], "big")
        if not (marcador == 0xFE or 0xE0 < marcador <= 0xEF):
            saida += dados[i:i + 2 + tamanho]     # marcador (2 bytes, fora da contagem) + tamanho (2) + conteúdo
        i += 2 + tamanho
    destino.write_bytes(saida)
    return len(dados), len(saida)


def main(arquivos: list[str]) -> None:
    """Remove os metadados de cada arquivo, sobrescrevendo-o, e confere o resultado."""
    for nome in arquivos:
        caminho = Path(nome)
        pixels = Image.open(caminho).convert("RGB")
        antes, depois = remover_exif(caminho, caminho)
        com_exif = Image.open(caminho)
        igual = ImageChops.difference(pixels, com_exif.convert("RGB")).getbbox() is None
        print(f"{caminho.name}: {antes} -> {depois} bytes | tags EXIF: {len(com_exif.getexif())} | "
              f"pixels idênticos aos originais: {'sim' if igual else 'NÃO'}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
