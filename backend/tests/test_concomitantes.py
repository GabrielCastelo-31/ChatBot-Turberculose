"""Testes unitários de parser CMED, normalização DCB, concomitantes e regra de duplicidade."""
import pytest
from backend.cmed_parser import (
    build_substance_search_terms,
    clean,
    parse_presentation,
    presentation,
    read_csv,
)
from backend.concomitants import interpret, normalize_concomitants
from backend.domain import InputError
from backend.medicine_names import extract_principles, principle_key, search_key
from backend.rules import RegraConcomitantes


def item(**changes):
    return {"categoria": "medicamento", "entrada_original": "  rifampicina ", **changes}


def test_medicine_names_normalizes_general_salts_and_preserves_inorganics():
    assert search_key("Losartana Potássica\xa0") == "losartana potassica"
    assert principle_key("21-ACETATO DE DEXAMETASONA") == "dexametasona"
    assert principle_key("FOSFATO DISSÓDICO DE DEXAMETASONA") == "dexametasona"
    assert principle_key("LOSARTANA POTÁSSICA") == "losartana"
    assert principle_key("DICLOFENACO SÓDICO") == "diclofenaco"
    assert principle_key("DICLOFENACO POTÁSSICO") == "diclofenaco"
    assert principle_key("DICLOFENACO DIETILAMÔNIO") == "diclofenaco"
    assert principle_key("DIPIRONA MONOIDRATADA") == "dipirona"
    assert principle_key("METAMIZOL") == "dipirona"
    assert principle_key("CLORIDRATO DE ETAMBUTOL") == "etambutol"
    assert principle_key("AMOXICILINA TRI-HIDRATADA") == "amoxicilina"
    assert principle_key("FUMARATO DE TENOFOVIR DESOPROXILA") == "tenofovir"
    assert principle_key("CLORETO DE SÓDIO") == "cloreto de sodio"
    assert principle_key("SULFATO FERROSO") == "sulfato ferroso"
    assert principle_key("GLUCONATO DE CÁLCIO") == "gluconato de calcio"
    assert principle_key("   ") == ""
    assert extract_principles("Rifampicina + Isoniazida + Cloridrato de Etambutol") == [
        "rifampicina", "isoniazida", "etambutol",
    ]


def test_cmed_parser_preserves_order_tracks_unknowns_and_ignores_package_dose(tmp_path):
    assert clean("  abc\xa0\xa0def  ") == "abc def"
    assert presentation("10 MG/G + 0,443 MG/G CREM DERM CT BG AL X 40 G") == (
        "10 MG/G + 0,443 MG/G", "Creme dermatológico", "Tópica",
    )
    assert presentation("(3 + 0,03) MG COM REV CT BL AL X 21")[0] == "(3 + 0,03) MG"
    assert presentation("20 MG/ML SOL INJ SC/IV CT FR X 5 ML")[2] == "Parenteral (SC/IV)"
    assert presentation("50 MG COM LIB PROL REV CT BL X 30")[1] == "Comprimido de liberação prolongada (REV)"
    assert presentation("COM CX X 30 MG")[0] == ""

    unknown = parse_presentation("100 MG PASTILHA NOVA CT CX X 10")
    assert not unknown.forma_reconhecida
    assert "PASTILHA" in unknown.abreviacao_desconhecida

    terms = build_substance_search_terms([("losartana potassica", "LOSARTANA POTÁSSICA")])
    assert terms == "losartana potassica | losartana"

    csv_file = tmp_path / "cmed.csv"
    csv_file.write_text(
        "SUBSTÂNCIA;PRODUTO;APRESENTAÇÃO;TIPO DE PRODUTO (STATUS DO PRODUTO);"
        "RESTRIÇÃO HOSPITALAR;REGISTRO;EAN 1;CÓDIGO GGREM;CLASSE TERAPÊUTICA;COMERCIALIZAÇÃO 2025\n"
        '"ZIDOVUDINA;LAMIVUDINA";BIOTESTE;300 MG + 150 MG COM REV CT BL X 60;Novo;Não;1;2;3;ARV;Sim\n'
        "PARACETAMOL;PASTILHA X;500 MG PASTILHA NOVA CT CX X 10;Similar;Sim;4;5;6;ANALG;Não\n"
        ";SEM PRODUTO;10 MG COM;Genérico;Não;7;8;9;X;Sim\n",
        encoding="utf-8-sig",
    )
    parsed = read_csv(csv_file)
    bio = next(p for p in parsed.products.values() if p["nome"] == "BIOTESTE")
    # Ordem do CSV preservada (ZIDOVUDINA antes de LAMIVUDINA, não alfabética)
    assert [name for _, name in bio["substancias"]] == ["ZIDOVUDINA", "LAMIVUDINA"]
    assert parsed.unknown_abbreviations["PASTILHA NOVA"] == 1

    bad_headers = tmp_path / "bad.csv"
    bad_headers.write_text("COLUNA_A;COLUNA_B\n1;2\n", encoding="utf-8-sig")
    with pytest.raises(ValueError, match="colunas esperadas"):
        read_csv(bad_headers)

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text(
        "SUBSTÂNCIA;PRODUTO;APRESENTAÇÃO;TIPO DE PRODUTO (STATUS DO PRODUTO);"
        "RESTRIÇÃO HOSPITALAR;REGISTRO;EAN 1;CÓDIGO GGREM;CLASSE TERAPÊUTICA;COMERCIALIZAÇÃO 2025\n",
        encoding="utf-8-sig",
    )
    with pytest.raises(ValueError, match="não contém produtos"):
        read_csv(empty_csv)


def test_interpret_follows_cmed_taxonomy_and_explicit_times():
    assert interpret("08:00 e 20:00") == ("INTERVALO_FIXO", 2.0, ["08:00", "20:00"], False)
    assert interpret("às 7h, 13h e 21h") == ("ROTINA_REFEICAO", 3.0, ["07:00", "13:00", "21:00"], False)
    assert interpret("a cada 8 horas") == ("INTERVALO_FIXO", 3.0, [], False)
    assert interpret("12/12h") == ("INTERVALO_FIXO", 2.0, [], False)
    assert interpret("3x/dia") == ("ROTINA_REFEICAO", 3.0, [], False)
    assert interpret("em jejum") == ("ROTINA_REFEICAO", 1.0, [], False)
    assert interpret("ao deitar") == ("ROTINA_REFEICAO", 1.0, [], False)
    assert interpret("1x por semana") == ("CICLICO_SEMANAL", round(1 / 7, 4), [], False)
    assert interpret("2x por semana") == ("CICLICO_SEMANAL", round(2 / 7, 4), [], False)
    assert interpret("dias alternados") == ("CICLICO_SEMANAL", 0.5, [], False)
    assert interpret("se necessário") == ("SOB_DEMANDA", None, [], False)
    assert interpret("terça e quando lembrar") == ("CUSTOM_TEXT", None, [], True)


def test_concomitants_normalization_and_validation():
    result = normalize_concomitants({
        "estado": "em_uso",
        "itens": [
            item(
                frequencia="1X_DIA",
                quantidade_por_tomada="1",
                unidade_tomada="comprimido",
                horarios=["08:00", "08:00"],
            ),
            item(
                frequencia="CUSTOM_TEXT",
                texto_frequencia=" 08:00 e 20:00 ",
            ),
        ],
    })["itens"]
    assert result[0]["tipo_aprazamento"] == "INTERVALO_FIXO"
    assert result[0]["tomadas_por_dia"] == 1.0
    assert result[0]["horarios"] == ["08:00"]
    assert result[0]["quantidade_por_tomada"] == "1"
    assert result[0]["unidade_tomada"] == "comprimido"
    assert result[0]["ancoras_agenda"] == ["08:00"]

    assert result[1]["entrada_original"] == "  rifampicina "
    assert result[1]["texto_frequencia"] == " 08:00 e 20:00 "
    assert result[1]["horarios_sugeridos"] == ["08:00", "20:00"]
    assert result[1]["tipo_aprazamento"] == "INTERVALO_FIXO"

    draft = item(frequencia="CUSTOM_TEXT", texto_frequencia="terça e quando lembrar")
    with pytest.raises(InputError, match="confirme"):
        normalize_concomitants({"estado": "em_uso", "itens": [draft]})
    saved = normalize_concomitants({"estado": "em_uso", "itens": [{**draft, "confirmada": True}]})["itens"][0]
    assert saved["tomadas_por_dia"] is None and saved["confirmada"]

    for bad in (
        [],
        {"estado": "invalido", "itens": []},
        {"estado": "nao_usa", "itens": [item()]},
        {"estado": "em_uso", "itens": [{"invalido": 1}]},
        {"estado": "em_uso", "itens": [item(categoria="x")]},
        {"estado": "em_uso", "itens": [item(entrada_original="   ")]},
        {"estado": "em_uso", "itens": [item(categoria="alimento", apresentacao_id=1)]},
        {"estado": "em_uso", "itens": [item(horarios=["25:00"])]},
        {"estado": "em_uso", "itens": [item(confirmada="sim")]},
        {"estado": "em_uso", "itens": [item(frequencia="CUSTOM_TEXT", texto_frequencia="   ")]},
        {"estado": "em_uso", "itens": [item(frequencia="24_24H")]},
    ):
        with pytest.raises(InputError):
            normalize_concomitants(bad)


def test_duplicate_detection_covers_free_text_manual_items_and_preserves_prescription_origin():
    rule = RegraConcomitantes(fonte="Protocolo TB/ILTB")
    record = {
        "prescricao": {"medicamentos": [{"nome": "Rifampicina + Isoniazida"}, {"nome": "Cloridrato de Piridoxina"}]},
        "concomitantes": normalize_concomitants({
            "estado": "em_uso",
            "itens": [
                item(apresentacao_id=1, horarios=["08:00"]),
                item(apresentacao_id=2, horarios=["08:00"]),
                item(entrada_original="Piridoxina 50 mg", concentracao="50 mg", horarios=["08:00"]),
                item(categoria="alimento", entrada_original="Leite", frequencia="SOS"),
            ],
        }),
    }
    record["concomitantes"]["itens"][0]["catalogo"] = {
        "substancias": [{"principio": "rifampicina"}], "concentracao": "300 mg",
    }
    record["concomitantes"]["itens"][1]["catalogo"] = {
        "substancias": [{"principio": "rifampicina"}], "concentracao": "300 mg",
    }
    results = rule.avaliar(record)
    repeats = [f for f in results if f.regra_id == "CONC-REPETICAO"]
    assert len(repeats) == 3
    # Mesmo na segunda repetição, a origem original "prescrição" não é sobrescrita
    assert all("com prescrição." in f.mensagem for f in repeats)
    assert any(f.regra_id == "CONC-IDENTIFICAR" for f in results)
    assert any(f.regra_id == "CONC-INTERACOES-PENDENTE" for f in results)
    assert all(f.fonte == "Protocolo TB/ILTB" for f in results)

    # Remover concomitantes repetidos limpa alertas
    record["concomitantes"]["itens"] = [record["concomitantes"]["itens"][-1]]
    assert not any(f.regra_id == "CONC-REPETICAO" for f in rule.avaliar(record))
    assert rule.avaliar({**record, "concomitantes": {"estado": "nao_usa", "itens": []}}) == []
    assert rule.avaliar({**record, "concomitantes": {"estado": "em_uso", "itens": []}})[0].regra_id == "CONC-ITENS"
    assert rule.avaliar({**record, "concomitantes": {"estado": "nao_informado", "itens": []}})[0].regra_id == "CONC-SITUACAO"
