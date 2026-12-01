from pathlib import Path
import shutil

BASE_DIR = Path(__file__).resolve().parent.parent
DESTINO = Path(__file__).resolve().parent / "public_site"

ORIGENS = ("usuario", "admin")


def arquivo_permitido(nome):
    nome = nome.lower()

    if nome.startswith("."):
        return False

    marcadores_backup = (
        ".bak",
        ".backup",
        ".before-",
        ".pre_",
        ".bak_",
    )

    return not any(marcador in nome for marcador in marcadores_backup)


def diretorio_permitido(nome):
    nome = nome.lower()

    return (
        not nome.startswith(".")
        and not nome.startswith("cd ")
        and nome not in {"__pycache__", "backups", "node_modules"}
    )


def main():
    if DESTINO.exists():
        raise SystemExit(
            f"Publicação já existe: {DESTINO}\n"
            "Nenhum arquivo foi alterado. Verifique antes de executar novamente."
        )

    DESTINO.mkdir(parents=True)

    total = 0

    for nome_origem in ORIGENS:
        origem = BASE_DIR / nome_origem
        destino = DESTINO / nome_origem

        if not origem.is_dir():
            raise SystemExit(f"Pasta de origem não encontrada: {origem}")

        for pasta_atual, diretorios, arquivos in __import__("os").walk(origem):
            pasta_atual = Path(pasta_atual)

            diretorios[:] = [
                nome for nome in diretorios
                if diretorio_permitido(nome)
                and not (pasta_atual / nome).is_symlink()
            ]

            pasta_relativa = pasta_atual.relative_to(origem)
            pasta_destino = destino / pasta_relativa
            pasta_destino.mkdir(parents=True, exist_ok=True)

            for nome in arquivos:
                arquivo = pasta_atual / nome

                if not arquivo_permitido(nome) or arquivo.is_symlink():
                    continue

                if not arquivo.is_file():
                    continue

                shutil.copy2(arquivo, pasta_destino / nome)
                total += 1

    print(f"Publicação preparada: {DESTINO}")
    print(f"Arquivos copiados: {total}")


if __name__ == "__main__":
    main()
