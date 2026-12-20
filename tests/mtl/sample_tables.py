"""Small synthetic MTL and PI Builder tables, one pair per table type. No real data."""

import pandas as pd

GXP_SEC_OK = "piadmins: A(r,w) | PI_View: A(r)"


def gxp_frames():
    mtl = pd.DataFrame(
        {
            "Name": ["TAG.B", "TAG.A", "TAG.C", " TAG.D ", None],
            "ObjectType": ["PIPoint"] * 5,
            "Version": [3.0, 3.0, 2.0, 1.0, 1.0],
            "zero": [0.0, 1.5, 10.0, None, 2.0],
            "span": ["100", 100.0, "TRUE", "abc", None],
            "descriptor": ["Temp  one", "Temp two", "", "x", "orphan"],
            "ptsecurity": [
                "piadmins: A(r,w) | PI_View: A(r)",
                "PI_View: A(r) | piadmins: A(w,r)",
                "piadmins: A(r)",
                None,
                None,
            ],
            "CreationDate": [45000.5, "01-Jan-2024 10:00:00", None, 45001.0, None],
            "instrumenttag": ["a", "b", "c", "d", "e"],
        }
    )
    pib = pd.DataFrame(
        {
            "Name": ["TAG.A", "TAG.B", "TAG.C", "TAG.E"],
            "ObjectType": ["PIPoint"] * 4,
            "zero": ["1.5", "0", "10", "7"],
            "span": ["100", "100", "true", "1"],
            "descriptor": ["Temp two", "Temp one", "changed", "new"],
            "ptsecurity": [
                "piadmins: A(r,w) | PI_View: A(r)",
                "piadmins: A(r,w) | PI_View: A(r)",
                "piadmins: A(r,w)",
                "piadmins: A(r,w)",
            ],
            "CreationDate": ["01-Jan-2024 10:00:00", "14-Mar-2023 12:00:00", "", ""],
            "instrumenttag": ["b", "a", "", "z"],
        }
    )
    return mtl, pib


def element_template_frames():
    rows = [
        ("ElementTemplate", "", "TplB"),
        ("AttributeTemplate", "TplB", "Attr2"),
        ("ElementTemplate", "", "TplA"),
        ("AttributeTemplate", "TplA", "Attr1"),
        ("AnalysisTemplate", "TplA", "An1"),
        ("TemplateAnalysisRule", "TplA\\An1", "Rule1"),
        ("NotificationRuleTemplate", "TplA", "Notif1"),
        (
            "DeliveryFormat",
            "ElementTemplates[TplA]/NotificationRuleTemplates[Notif1]",
            "Fmt1",
        ),
        (
            "DeliveryFormatProperty",
            "ElementTemplates[TplA]/NotificationRuleTemplates[Notif1]/DeliveryFormats[Fmt1]",
            "Prop1",
        ),
        ("TemplateExtendedProperty", "TplA", "Ext"),
    ]
    mtl = pd.DataFrame(rows, columns=["ObjectType", "Parent", "Name"])
    mtl["Version"] = 4
    mtl["securitystring"] = [
        "Administrators: A(w,rd,wd,d,a,an) | Asset Analytics: A(r,w,rd,wd,an)"
    ] * len(mtl)
    mtl["AttributeValue"] = [None, 1.0, None, "2", None, None, None, None, None, None]
    pib = mtl.drop(columns=["Version"]).iloc[::-1].reset_index(drop=True).copy()
    pib["AttributeValue"] = pib["AttributeValue"].astype(object)
    pib.loc[0, "AttributeValue"] = "5"
    pib.loc[1, "securitystring"] = "Administrators: A(r,w,rd,wd,d,a,an)"
    return mtl, pib


def element_frames():
    mtl = pd.DataFrame(
        {
            "ObjectType": ["Element", "Attribute", "Element", "Analysis", "Attribute"],
            "Parent": [
                "\\\\Site",
                "\\\\Site\\Unit1",
                "\\\\Site",
                "\\\\Site\\Unit2",
                "\\\\Site\\Unit2",
            ],
            "Name": ["Unit2", "Temp", "Unit1", "Calc", "Press"],
            "Template": ["T", "", "T", "", ""],
            "Version": [1, 1, 1, 1, 1],
        }
    )
    pib = mtl.drop(columns=["Version"]).copy()
    return mtl, pib


def digital_frames():
    mtl = pd.DataFrame(
        {
            "ObjectType": [
                "DigitalState",
                "DigitalStateSet",
                "DigitalState",
                "DigitalStateSet",
                "DigitalState",
            ],
            "Parent": ["SetB", "", "SetA", "", "SetB"],
            "Name": ["On", "SetB", "Off", "SetA", "Off"],
            "EnumerationValue": [1.0, None, 0.0, None, 0],
            "Version": [2, 2, 2, 2, 2],
        }
    )
    pib = mtl.drop(columns=["Version"]).copy()
    pib["EnumerationValue"] = pib["EnumerationValue"].astype(object)
    pib.loc[0, "EnumerationValue"] = "9"
    return mtl, pib


CASES = {
    "MTL GxP-VAL": gxp_frames,
    "CMD-Element Templates-VAL": element_template_frames,
    "CMD-Elements-Build": element_frames,
    "MTL-Digital Sets-VAL&PROD": digital_frames,
}

FILTERS = ["TAG.A", "*A*", "", "Tpl*"]

SECURITY_STRINGS = [
    (
        "MTL GxP-VAL",
        "ptsecurity",
        "piadmins: A(r,w) | PI_View: A(r)",
        "PI_View:A(r)|piadmins:A(w, r)",
    ),
    (
        "MTL GxP-VAL",
        "ptsecurity",
        "piadmins: A(r,w)",
        "piadmins: A(r,w) | PI_XYZW_Ops: A(r) | PI_Engineers: A(r,w)",
    ),
    (
        "CMD-Elements-Build",
        "securitystring",
        "Administrators: A(r,w,rd,wd,d,a,an,s,x)",
        "Administrators: A(r,w,rd,wd,d,a,an)| PI Web API Admins (DEDA1W101655): A(r)",
    ),
    (
        "CMD-Element Templates-VAL",
        "securitystring",
        "Administrators: A(w,rd,wd,d,a,an)",
        "Administrators: A(w,rd,wd,d,a,bogus)",
    ),
    (
        "CMD-Element Templates-VAL",
        "securitystring",
        "Administrators: D(r) | Asset Analytics: A(w)",
        "Asset Analytics: A(w)",
    ),
]
