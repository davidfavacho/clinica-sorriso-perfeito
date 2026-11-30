
from django.db import migrations


def cadastrar_catalogo_fdi(apps, schema_editor):

    Dente = apps.get_model("odontograma", "Dente")
    FaceDentaria = apps.get_model("odontograma", "FaceDentaria")

    dentes = []

    nomes_permanentes = {
        1: "Incisivo central",
        2: "Incisivo lateral",
        3: "Canino",
        4: "Primeiro pré-molar",
        5: "Segundo pré-molar",
        6: "Primeiro molar",
        7: "Segundo molar",
        8: "Terceiro molar",
    }

    nomes_deciduos = {
        1: "Incisivo central decíduo",
        2: "Incisivo lateral decíduo",
        3: "Canino decíduo",
        4: "Primeiro molar decíduo",
        5: "Segundo molar decíduo",
    }

    for quadrante in range(1, 5):
        for posicao in range(1, 9):
            codigo = f"{quadrante}{posicao}"

            dentes.append(
                Dente(
                    codigo_fdi=codigo,
                    nome=nomes_permanentes[posicao],
                    denticao="PERMANENTE",
                    posicao=posicao,
                    ativo=True,
                )
            )

    for quadrante in range(5, 9):
        for posicao in range(1, 6):
            codigo = f"{quadrante}{posicao}"

            dentes.append(
                Dente(
                    codigo_fdi=codigo,
                    nome=nomes_deciduos[posicao],
                    denticao="DECIDUO",
                    posicao=posicao,
                    ativo=True,
                )
            )

    Dente.objects.bulk_create(
        dentes,
        ignore_conflicts=True,
    )

    faces = []

    dentes_cadastrados = Dente.objects.all()

    for dente in dentes_cadastrados:

        quadrante = int(dente.codigo_fdi[0])
        posicao = int(dente.codigo_fdi[1])

        faces_dente = [
            "VESTIBULAR",
            "MESIAL",
            "DISTAL",
        ]

        if quadrante in [1, 2, 5, 6]:
            faces_dente.append("PALATINA")
        else:
            faces_dente.append("LINGUAL")

        if posicao <= 3:
            faces_dente.append("INCISAL")
        else:
            faces_dente.append("OCLUSAL")

        for face in faces_dente:
            faces.append(
                FaceDentaria(
                    dente_id=dente.id,
                    nome=face,
                )
            )

    FaceDentaria.objects.bulk_create(
        faces,
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("odontograma", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            cadastrar_catalogo_fdi,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
