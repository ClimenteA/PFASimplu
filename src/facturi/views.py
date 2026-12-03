import json
import logging

from django.contrib import messages
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views import View

from setari.models import SetariModel, are_cod_tva_intracomunitar
from utils.localitati import lista_localitati
from utils.views import (
    download_model_csv_or_xlsx,
    get_cautare,
    get_page_items,
    handle_delete_id_query_param,
)

from .forms import FacturaForm
from .generare import genereaza_documente
from .models import NOTA_TAXARE_INVERSA_VIES, FacturaModel

logger = logging.getLogger(__name__)

NOTE_UE_VIES_JSON = json.dumps(NOTA_TAXARE_INVERSA_VIES, ensure_ascii=False)

CAUTARE_COLOANE = {
    "cif": ("CIF/CUI/VAT", ["cif"]),
    "nume": ("Nume", ["nume"]),
    "valuta": ("Valuta", ["valuta"]),
    "serie": ("Serie", ["serie"]),
    "numar": ("Numar", ["numar"]),
    "email": ("Email", ["email"]),
    "telefon": ("Telefon", ["telefon"]),
    "data_scadenta": ("Scadenta", ["data_scadenta"]),
}


class FacturiSearchClientName(View):
    def get(self, request, client_name: str):

        subquery = (
            FacturaModel.objects.filter(
                nume=OuterRef("nume"), nume__icontains=client_name
            )
            .order_by("-data_inserarii")
            .values("pk")[:1]
        )

        results = FacturaModel.objects.filter(pk__in=Subquery(subquery)).order_by(
            "-data_inserarii"
        )[:10]

        return JsonResponse(list(results.values()), safe=False)


class FacturiDescarcareView(View):
    def get(self, request):
        return download_model_csv_or_xlsx(request, FacturaModel, "facturi")


class FacturiView(View):
    def get(self, request):
        result = SetariModel.objects.first()
        if not result:
            messages.add_message(
                request,
                messages.ERROR,
                "Introdu datele PFA-ului tau!",
                extra_tags="🟥 Date necompletate!",
            )
            return redirect("/setari/")

        redirect_from_delete = handle_delete_id_query_param(request, FacturaModel)
        if redirect_from_delete:
            return redirect_from_delete

        q_cautare, context_cautare = get_cautare(request, CAUTARE_COLOANE)
        form, page_items = get_page_items(
            request, FacturaForm, FacturaModel, cautare=q_cautare
        )
        return render(
            request,
            template_name="facturi.html",
            context={
                "facturi_form": form,
                "unitati_de_masura": unitati_de_masura,
                "lista_localitati": lista_localitati,
                "note_ue_vies_json": NOTE_UE_VIES_JSON,
                "are_cod_tva": are_cod_tva_intracomunitar(),
                "page_items": page_items,
                **context_cautare,
            },
        )

    def post(self, request, *args, **kwargs):

        form = FacturaForm(request.POST)

        if not form.is_valid():
            logger.warning("Formular factura invalid: %s", form.errors)
            messages.add_message(
                request,
                messages.ERROR,
                "Nu am putut inregistra factura!",
                extra_tags="🟥 Eroare!",
            )
            q_cautare, context_cautare = get_cautare(request, CAUTARE_COLOANE)
            _, page_items = get_page_items(
                request, FacturaForm, FacturaModel, cautare=q_cautare
            )
            return render(
                request,
                "facturi.html",
                {
                    "facturi_form": form,
                    "unitati_de_masura": unitati_de_masura,
                    "lista_localitati": lista_localitati,
                    "note_ue_vies_json": NOTE_UE_VIES_JSON,
                    "are_cod_tva": are_cod_tva_intracomunitar(),
                    "page_items": page_items,
                    **context_cautare,
                },
            )

        factura = None
        try:
            # Factura se salveaza in aceeasi tranzactie cu documentele: daca
            # generarea PDF/XML esueaza, nu ramane o inregistrare fara fisiere.
            with transaction.atomic():
                factura = form.save()
                genereaza_documente(factura)
        except Exception as err:
            logger.exception("Generarea documentelor pentru factura a esuat")
            if factura:
                for fisier in (
                    factura.fisier_efactura_xml,
                    factura.fisier_factura_pdf,
                ):
                    if fisier:
                        fisier.delete(save=False)
            messages.add_message(
                request, messages.ERROR, str(err), extra_tags="🟥 Eroare!"
            )
            return redirect("/facturi/")
        messages.add_message(
            request,
            messages.SUCCESS,
            "Datele au fost salvate!",
            extra_tags="✅ Succes!",
        )
        return redirect("/facturi/")


unitati_de_masura = {
    "13": "13 - Ratia",
    "14": "14 - Doza",
    "56": "56 - Sitas",
    "57": "57 - Plasa",
    "74": "74 - Milipascal",
    "77": "77 - Milli-inch",
    "81": "81 - Henry",
    "91": "91 - Stokes",
    "2C": "2C - Roentgen",
    "2G": "2G - Volt AC",
    "2H": "2H - Volt DC",
    "2N": "2N - Decibel",
    "2P": "2P - Kilobyte",
    "2R": "2R - Kilocurie",
    "2U": "2U - Megagram",
    "2Z": "2Z - Milivolt",
    "3B": "3B - Megajoule",
    "3C": "3C - Luna om",
    "4G": "4G - Microlitru",
    "4K": "4K - Milliamper",
    "4L": "4L - Megabyte",
    "4O": "4O - Microfarad",
    "4T": "4T - Picofarad",
    "5E": "5E - MMSCF/zi",
    "A11": "A11 - Angstrom",
    "A14": "A14 - Barn",
    "A43": "A43 - Tona TWD",
    "A47": "A47 - Decitex",
    "A49": "A49 - Denier",
    "A59": "A59 - Okta",
    "A68": "A68 - Exajoule",
    "A76": "A76 - Gal",
    "A87": "A87 - Gigaohm",
    "A9": "A9 - Rata",
    "A90": "A90 - Gigawatt",
    "A91": "A91 - Gon",
    "A95": "A95 - Gray",
    "A99": "A99 - Bit",
    "ACR": "ACR - Ar",
    "AD": "AD - Byte",
    "AK": "AK - stanjen",
    "AMP": "AMP - Amper",
    "AS": "AS - Sortiment",
    "AY": "AY - Multime",
    "B17": "B17 - Credit",
    "B19": "B19 - Cifra",
    "B30": "B30 - Gibit",
    "B45": "B45 - Kilomol",
    "B49": "B49 - Kiloohm",
    "B68": "B68 - Gigabit",
    "B7": "B7 - Ciclu",
    "B75": "B75 - Megaohm",
    "B78": "B78 - Megavolt",
    "B85": "B85 - Microbar",
    "B94": "B94 - Microohm",
    "BB": "BB - Caseta",
    "C11": "C11 - Miligal",
    "C15": "C15 - Milijoul",
    "C18": "C18 - Millimol",
    "C21": "C21 - Kibibit",
    "C31": "C31 - Miliwatt",
    "C34": "C34 - Mol",
    "C37": "C37 - Kilobit",
    "C49": "C49 - Nanowatt",
    "C50": "C50 - Neper",
    "C59": "C59 - Octava",
    "C63": "C63 - Parsec",
    "C69": "C69 - Fon",
    "C75": "C75 - Picowatt",
    "C80": "C80 - Rad",
    "C81": "C81 - Radian",
    "CDL": "CDL - Candela",
    "CEN": "CEN - Suta",
    "CG": "CG - Card",
    "COU": "COU - Coulomb",
    "CUR": "CUR - Curie",
    "CWI": "CWI - Chintal",
    "D11": "D11 - Mebibit",
    "D13": "D13 - Sievert",
    "D15": "D15 - Son",
    "D31": "D31 - Terawatt",
    "D33": "D33 - Tesla",
    "D34": "D34 - Tex",
    "D36": "D36 - Megabit",
    "D44": "D44 - Var",
    "D65": "D65 - Bustean",
    "D91": "D91 - REM",
    "DAA": "DAA - Decare",
    "DAD": "DAD - Decada",
    "DEC": "DEC - Deceniu",
    "DG": "DG - Decigrama",
    "DJ": "DJ - Decagrama",
    "DPC": "DPC - Duzina",
    "DTN": "DTN - Decitona",
    "DZN": "DZN - Duzina",
    "E12": "E12 - Mille",
    "E19": "E19 - Ping",
    "E21": "E21 - Actiuni",
    "E22": "E22 - TEU",
    "E23": "E23 - Pneu",
    "E27": "E27 - Doza",
    "E34": "E34 - Gigabyte",
    "E35": "E35 - Terabyte",
    "E36": "E36 - Petabyte",
    "E37": "E37 - Pixel",
    "E45": "E45 - Miliohm",
    "E53": "E53 - Test",
    "E57": "E57 - Zona",
    "E59": "E59 - Exbibyte",
    "E60": "E60 - Pebibyte",
    "E61": "E61 - Tebibyte",
    "E62": "E62 - Gibibyte",
    "E63": "E63 - Mebibyte",
    "E64": "E64 - Kibibyte",
    "E78": "E78 - Petabit",
    "E83": "E83 - Terabit",
    "F13": "F13 - Slug",
    "FAR": "FAR - Farad",
    "FH": "FH - Micromol",
    "FL": "FL - Tona fulgi",
    "FOT": "FOT - Pas",
    "G23": "G23 - Peck",
    "G26": "G26 - Ster",
    "GRO": "GRO - Brut",
    "GV": "GV - Gigajoule",
    "H44": "H44 - Teraohm",
    "HA": "HA - Hank",
    "HBA": "HBA - Hectobar",
    "HEA": "HEA - Capete",
    "HTZ": "HTZ - Hertz",
    "IE": "IE - Persoana",
    "INH": "INH - Inch",
    "INQ": "INQ - Inch cub",
    "J13": "J13 - Grad API",
    "J38": "J38 - Baud",
    "J54": "J54 - Megabaud",
    "J83": "J83 - Clo",
    "JOU": "JOU - Joule",
    "K50": "K50 - Kilobaud",
    "K6": "K6 - Kilolitrul",
    "KA": "KA - Disc",
    "KAT": "KAT - Katal",
    "KBA": "KBA - Kilobar",
    "KEL": "KEL - Kelvin",
    "XUN": "XUN - Unitate",
    "KLX": "KLX - Kilolux",
    "KNT": "KNT - Nod",
    "KT": "KT - Kit",
    "KTN": "KTN - Kilotona",
    "KVR": "KVR - Kilovar",
    "KVT": "KVT - Kilovolt",
    "KWT": "KWT - Kilowatt",
    "L95": "L95 - An comun",
    "LBR": "LBR - Livra",
    "LEF": "LEF - Frunza",
    "LK": "LK - Link",
    "LN": "LN - Lungime",
    "LR": "LR - Strat",
    "LTR": "LTR - Litru",
    "LUM": "LUM - Lumen",
    "LUX": "LUX - Lux",
    "M19": "M19 - Beaufort",
    "M43": "M43 - Mil",
    "M44": "M44 - Rotatie",
    "M5": "M5 - Microcurie",
    "M50": "M50 - Furlong",
    "M56": "M56 - Se agita",
    "M7": "M7 - Micro-inch",
    "M72": "M72 - Bel",
    "M76": "M76 - Poundal",
    "M78": "M78 - Iaz",
    "M83": "M83 - Denier",
    "M86": "M86 - Pfund",
    "MAR": "MAR - Megavar",
    "MAW": "MAW - Megawatt",
    "MBR": "MBR - Milibar",
    "MC": "MC - Microgram",
    "MGM": "MGM - Miligram",
    "MLD": "MLD - Biliard",
    "MON": "MON - Luna",
    "MTR": "MTR - Metru",
    "N94": "N94 - Franklin",
    "N96": "N96 - Biot",
    "N97": "N97 - Gilbert",
    "N99": "N99 - Picovolt",
    "NEW": "NEW - Newton",
    "NF": "NF - Mesaj",
    "NIL": "NIL - Nul",
    "NL": "NL - Sarcina",
    "NT": "NT - Tona neta",
    "OA": "OA - Panou",
    "ODG": "ODG - Gram ODS",
    "OHM": "OHM - Ohm",
    "P1": "P1 - Procent",
    "P12": "P12 - Gama",
    "P22": "P22 - Nanoohm",
    "P30": "P30 - Lambert",
    "P31": "P31 - Stilb",
    "P40": "P40 - Langley",
    "P88": "P88 - Rhe",
    "PAL": "PAL - Pascal",
    "PD": "PD - Pad",
    "PI": "PI - Pas",
    "PR": "PR - Pereche",
    "PTN": "PTN - Portiune",
    "Q11": "Q11 - Erlang",
    "Q12": "Q12 - Octet",
    "Q14": "Q14 - Shannon",
    "Q15": "Q15 - Hartley",
    "Q25": "Q25 - Dioptru",
    "Q3": "Q3 - Masa",
    "QR": "QR - Quire",
    "R1": "R1 - Pica",
    "RM": "RM - Ream",
    "ROM": "ROM - Camera",
    "SCO": "SCO - Punctaj",
    "SCR": "SCR - Scrupula",
    "SET": "SET - Set",
    "SG": "SG - Segment",
    "SIE": "SIE - Siemens",
    "SQ": "SQ - Patrat",
    "SR": "SR - Benzi",
    "STC": "STC - Stick",
    "STW": "STW - Paie",
    "SW": "SW - Skein",
    "SX": "SX - Transport",
    "SYR": "SYR - Seringa",
    "TST": "TST - Zece set",
    "U1": "U1 - Tratament",
    "U2": "U2 - Comprimat",
    "VLT": "VLT - Volt",
    "W2": "W2 - Kg umed",
    "WCD": "WCD - Cordonul",
    "WE": "WE - Tona umeda",
    "WEB": "WEB - Weber",
    "WHR": "WHR - Ora Watt",
    "WSD": "WSD - Standard",
    "WTT": "WTT - Watt",
    "YRD": "YRD - Yard",
    "ZP": "ZP - Pagina",
    "XAE": "XAE - Aerosoli",
    "XAL": "XAL - Bila",
    "XAT": "XAT - Atomizor",
    "XAV": "XAV - Capsula",
    "XB4": "XB4 - Centura",
    "XBA": "XBA - Baril",
    "XBB": "XBB - Bobina",
    "XBD": "XBD - Board",
    "XBE": "XBE - Pachet",
    "XBG": "XBG - Sac",
    "XBH": "XBH - Buchet",
    "XBJ": "XBJ - Galeata",
    "XBK": "XBK - Cos",
    "XBM": "XBM - Bazin",
    "XBR": "XBR - Bar",
    "XBT": "XBT - Surub",
    "XBX": "XBX - Cutie",
    "XCC": "XCC - Churn",
    "XCE": "XCE - Creel",
    "XCF": "XCF - Cufar",
    "XCG": "XCG - Cusca",
    "XCH": "XCH - Piept",
    "XCI": "XCI - Canistra",
    "XCJ": "XCJ - Cosciug",
    "XCK": "XCK - Butoias",
    "XCL": "XCL - Bobina",
    "XCM": "XCM - Card",
    "XCQ": "XCQ - Cartus",
    "XCR": "XCR - Lada",
    "XCU": "XCU - Cupa",
    "XCV": "XCV - Coperta",
    "XCY": "XCY - Cilindru",
    "XCZ": "XCZ - Canvas",
    "XDR": "XDR - Tambur",
    "XEN": "XEN - Plic",
    "XFB": "XFB - FlexiBag",
    "XFI": "XFI - Bradkin",
    "XFL": "XFL - Balon",
    "XFR": "XFR - Cadru",
    "XGI": "XGI - Grinzi",
    "XHN": "XHN - Umeras",
    "XIN": "XIN - Lingou",
    "XJG": "XJG - Ulcior",
    "XJR": "XJR - Borcan",
    "XJT": "XJT - Jutebag",
    "XKI": "XKI - Kit",
    "XLE": "XLE - Bagaj",
    "XLG": "XLG - Jurnal",
    "XLT": "XLT - Lot",
    "XLU": "XLU - Lug",
    "XLV": "XLV - Liftvan",
    "XMT": "XMT - Mat",
    "XNS": "XNS - Cuib",
    "XNT": "XNT - Plasa",
    "XOK": "XOK - Bloc",
    "XOT": "XOT - Octabina",
    "XP2": "XP2 - Pan",
    "XPA": "XPA - Pachet",
    "XPC": "XPC - Parcela",
    "XPG": "XPG - Placa",
    "XPH": "XPH - Ulcior",
    "XPI": "XPI - Teava",
    "XPJ": "XPJ - Punnet",
    "XPK": "XPK - Pachet",
    "XPL": "XPL - Galeata",
    "XPN": "XPN - Scandura",
    "XPO": "XPO - Husa",
    "XPT": "XPT - Oala",
    "XPU": "XPU - Tava",
    "XPX": "XPX - Palet",
    "XRD": "XRD - Tija",
    "XRG": "XRG - Inel",
    "XRK": "XRK - Rack",
    "XRL": "XRL - Rola",
    "XRO": "XRO - Rola",
    "XRT": "XRT - ReDNet",
    "XSA": "XSA - Sack",
    "XSB": "XSB - Lespede",
    "XSD": "XSD - Ax",
    "XSH": "XSH - Plic",
    "XSO": "XSO - Bobina",
    "XSU": "XSU - Valiza",
    "XSY": "XSY - Maneca",
    "XTB": "XTB - Cada",
    "XTE": "XTE - Pneu",
    "XTI": "XTI - Cravata",
    "XTN": "XTN - Staniu",
    "XTO": "XTO - Tun",
    "XTR": "XTR - Trunchi",
    "XTS": "XTS - Truss",
    "XTU": "XTU - Tub",
    "XVA": "XVA - VAT",
    "XVI": "XVI - Flacon",
    "XVK": "XVK - Vanpack",
    "XVN": "XVN - Vehicul",
    "XZB": "XZB - Sac mare",
    "MRD": "MRD - Zi metru",
    "Z9": "Z9 - nanomol",
    "XO2": "XO2 - Carucior",
    "XOR": "XOR -",
    "XSX": "XSX - Set",
    "11": "11 - Tinuta",
    "H87": "H87 - Bucata",
    "5B": "5B - Lot",
    "C62": "C62 - Unitate",
    "GRM": "GRM - Gram",
    "KGM": "KGM - Kilogram",
    "C0": "C0 - Apel",
    "D63": "D63 - Carte",
    "DAY": "DAY - Zi",
    "ANN": "ANN - An",
    "JWL": "JWL - Carat",
    "10": "10 - Grup",
    "EA": "EA - Unitate",
    "1I": "1I - Rata fixa",
    "HUR": "HUR - Ora",
}
