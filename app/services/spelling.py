"""美式拼写 → 英式拼写映射（PTE 备考统一英式）。

- US_TO_UK：显式词对词映射（含派生形态）。-ize/-yze 动词由基础词表在模块
  加载时自动展开 -ized/-izes/-izing/-ization/-izational/-izer/-izable 等派生。
- to_british(text)：逐词替换、保留大小写；不在表中的词原样保留。
- 英美同形词（prize/size/capsize/exercise/supervise…）不收入。
- 语境相关词与语法差异词刻意不收入自动映射，需按语境人工判断：
  license(名 licence/动 license)、practice(名 practice/动 practise)、
  meter(长度 metre/仪表 meter)、story(故事/楼层 storey)、
  tire(轮胎 tyre/疲倦 tire)、curb(路缘 kerb)、
  draft(草稿/啤酒·气流 draught)、check(支票 cheque)、disk(唱片 disc)、
  inquiry(一般询问 enquiry)、program(节目 programme)、
  whiskey(威士忌 whisky)、gotten(语法习惯，且避免误伤 ill-gotten)。
- 专名/固定短语提示：rigor mortis、Dorian Gray、Prolog 语言、UI dialog box
  在英式中通常保留原拼写，批量替换后建议留意。
"""
import re

# ---- -ize → -ise 动词（显式列举，保证 prize/size/capsize 等不被误伤；
#      含双差异的词如 anesthetize/tranquilize/colorize 放下方显式映射）----
_IZE_VERBS = [
    "actualize", "aggrandize", "americanize", "anglicize",
    "anthologize", "antagonize", "apologize", "atomize", "authorize",
    "balkanize", "baptize", "bastardize", "brutalize", "cannibalize",
    "canonize", "capitalize", "caramelize", "categorize", "centralize",
    "characterize", "civilize", "circularize", "collectivize", "colonize",
    "commercialize", "compartmentalize", "computerize", "conceptualize",
    "concretize", "contextualize", "conventionalize", "criminalize",
    "criticize", "crystallize", "customize", "decentralize", "decolonize",
    "decriminalize", "dehumanize", "deindustrialize", "demilitarize",
    "democratize", "demoralize", "desensitize", "destabilize",
    "destigmatize", "digitize", "disincentivize", "disorganize",
    "dramatize", "economize", "editorialize", "emphasize", "empathize",
    "energize", "epitomize", "equalize", "evangelize", "extemporize",
    "externalize", "factorize", "familiarize", "fantasize", "fertilize",
    "fictionalize", "finalize", "formalize", "fossilize", "fraternize",
    "galvanize", "generalize", "ghettoize", "glamorize", "globalize",
    "harmonize", "homogenize", "hospitalize", "humanize", "hybridize",
    "hypnotize", "idealize", "idolize", "illegalize", "immortalize",
    "immunize", "incentivize", "individualize", "industrialize",
    "initialize", "institutionalize", "intellectualize", "internalize",
    "internationalize", "italicize", "itemize", "jeopardize", "legalize",
    "legitimize", "liberalize", "lionize", "liquidize", "localize",
    "magnetize", "marginalize", "materialize", "maximize", "mechanize",
    "memorialize", "memorize", "mesmerize", "metabolize", "metastasize",
    "militarize", "miniaturize", "minimize", "mobilize", "modernize",
    "modularize", "moisturize", "monetize", "monopolize", "moralize",
    "motorize", "municipalize", "mythologize", "nasalize", "nationalize",
    "naturalize", "neutralize", "normalize", "notarize", "optimize",
    "organize", "ostracize", "overemphasize", "overgeneralize", "oxidize",
    "parallelize", "parameterize", "parasitize", "pasteurize", "patronize",
    "penalize", "personalize", "philosophize", "plagiarize", "plasticize",
    "pluralize", "polarize", "politicize", "pollinize", "polymerize",
    "popularize", "pressurize", "prioritize", "privatize",
    "professionalize", "propagandize", "proselytize", "publicize",
    "pulverize", "quantize", "radicalize", "randomize", "rationalize",
    "realize", "reauthorize", "recategorize", "recognize",
    "reconceptualize", "regionalize", "regularize", "reindustrialize",
    "reorganize", "reprioritize", "revitalize", "revolutionize",
    "rhapsodize", "ritualize", "robotize", "romanticize", "routinize",
    "sanitize", "satirize", "scandalize", "scrutinize", "secularize",
    "sensationalize", "sensitize", "sentimentalize", "serialize",
    "sermonize", "signalize", "singularize", "slenderize", "socialize",
    "solemnize", "soliloquize", "specialize", "stabilize", "standardize",
    "sterilize", "stigmatize", "strategize", "subsidize", "summarize",
    "symbolize", "synchronize", "sympathize", "synthesize", "systematize",
    "tantalize", "temporize", "tenderize", "terrorize", "theorize",
    "traumatize", "trivialize", "tyrannize", "underutilize", "unionize",
    "universalize", "urbanize", "utilize", "vandalize", "vaporize",
    "verbalize", "victimize", "visualize", "vitalize", "vocalize",
    "vulcanize", "vulgarize", "weaponize", "westernize", "winterize",
    "womanize",
]

# ---- -yze → -yse ----
_YZE_VERBS = [
    "analyze", "catalyze", "dialyze", "electrolyze", "hydrolyze",
    "paralyze", "psychoanalyze",
]


def _ize_forms(verb: str) -> dict[str, str]:
    """organize → organise/organises/organised/organising/organisation/
    organisational/organiser/organisable 等形态展开。"""
    stem = verb[:-3]                      # organ
    uk = stem + "ise"
    return {
        verb: uk,
        verb + "s": uk + "s",
        verb + "d": uk + "d",
        verb[:-1] + "ing": uk[:-1] + "ing",
        verb[:-1] + "ingly": uk[:-1] + "ingly",
        stem + "ization": stem + "isation",
        stem + "izations": stem + "isations",
        stem + "izational": stem + "isational",
        stem + "izationally": stem + "isationally",
        stem + "izer": stem + "iser",
        stem + "izers": stem + "isers",
        stem + "izable": stem + "isable",
        stem + "izably": stem + "isably",
        stem + "izability": stem + "isability",
    }


def _yze_forms(verb: str) -> dict[str, str]:
    """analyze → analyse/analyses/analysed/analysing/analyser/analysable。"""
    stem = verb[:-3]                      # anal
    uk = stem + "yse"
    return {
        verb: uk,
        verb + "s": uk + "s",
        verb + "d": uk + "d",
        verb[:-1] + "ing": uk[:-1] + "ing",
        stem + "yzer": stem + "yser",
        stem + "yzers": stem + "ysers",
        stem + "yzable": stem + "ysable",
    }


US_TO_UK: dict[str, str] = {}
for _v in _IZE_VERBS:
    US_TO_UK.update(_ize_forms(_v.lower()))
for _v in _YZE_VERBS:
    US_TO_UK.update(_yze_forms(_v.lower()))

# ---- 其余显式词对（含常用派生形态与双差异词）----
US_TO_UK.update({
    # -ize 否定/前缀形容词与派生（原形未必作为独立动词使用）
    "unauthorized": "unauthorised",
    "unorganized": "unorganised",
    "unrecognized": "unrecognised",
    "unrecognizable": "unrecognisable",
    "unrecognizably": "unrecognisably",
    "uncivilized": "uncivilised",
    "unspecialized": "unspecialised",
    "unstandardized": "unstandardised",
    "unsubsidized": "unsubsidised",
    "unutilized": "unutilised",
    "unpublicized": "unpublicised",
    "unprioritized": "unprioritised",
    "unserialized": "unserialised",
    "unoptimized": "unoptimised",
    "unmonetized": "unmonetised",
    "unpasteurized": "unpasteurised",
    "unsanitized": "unsanitised",
    "unmetabolized": "unmetabolised",
    "unpolarized": "unpolarised",
    "unrealized": "unrealised",
    "unsocialized": "unsocialised",
    "overspecialized": "overspecialised",
    "overspecialization": "overspecialisation",

    # 双差异词（-l-→-ll- 或 e→ae 同时叠加 -ize→-ise）
    "tranquility": "tranquillity",
    "tranquilize": "tranquillise",
    "tranquilizes": "tranquillises",
    "tranquilized": "tranquillised",
    "tranquilizing": "tranquillising",
    "tranquilizer": "tranquilliser",
    "tranquilizers": "tranquillisers",
    "anesthesia": "anaesthesia",
    "anesthetic": "anaesthetic",
    "anesthetics": "anaesthetics",
    "anesthetist": "anaesthetist",
    "anesthetists": "anaesthetists",
    "anesthesiology": "anaesthesiology",
    "anesthesiologist": "anaesthesiologist",
    "anesthesiologists": "anaesthesiologists",
    "anesthetize": "anaesthetise",
    "anesthetizes": "anaesthetises",
    "anesthetized": "anaesthetised",
    "anesthetizing": "anaesthetising",
    "anesthetization": "anaesthetisation",

    # -or → -our
    "color": "colour", "colors": "colours", "colored": "coloured",
    "coloring": "colouring", "colorful": "colourful",
    "colorless": "colourless", "colorant": "colourant",
    "colorize": "colourise", "colorizes": "colourises",
    "colorized": "colourised", "colorizing": "colourising",
    "colorization": "colourisation", "colorizer": "colouriser",
    "colorizers": "colourisers",
    "discolor": "discolour", "discolors": "discolours",
    "discolored": "discoloured", "discoloring": "discolouring",
    "discoloration": "discolouration",
    "watercolor": "watercolour", "watercolors": "watercolours",
    "multicolored": "multicoloured", "tricolor": "tricolour",
    "bicolor": "bicolour",
    "favor": "favour", "favors": "favours", "favored": "favoured",
    "favoring": "favouring", "favorable": "favourable",
    "favorably": "favourably", "unfavorable": "unfavourable",
    "unfavorably": "unfavourably", "favorite": "favourite",
    "favorites": "favourites", "favoritism": "favouritism",
    "honor": "honour", "honors": "honours", "honored": "honoured",
    "honoring": "honouring", "honorable": "honourable",
    "honorably": "honourably", "dishonor": "dishonour",
    "dishonors": "dishonours", "dishonored": "dishonoured",
    "dishonoring": "dishonouring", "dishonorable": "dishonourable",
    "dishonorably": "dishonourably",
    "labor": "labour", "labors": "labours", "labored": "laboured",
    "laboring": "labouring", "laborer": "labourer",
    "laborers": "labourers", "belabor": "belabour",
    "belabors": "belabours", "belabored": "belaboured",
    "belaboring": "belabouring",
    "neighbor": "neighbour", "neighbors": "neighbours",
    "neighborhood": "neighbourhood", "neighborhoods": "neighbourhoods",
    "neighboring": "neighbouring", "neighborly": "neighbourly",
    "neighborliness": "neighbourliness", "unneighborly": "unneighbourly",
    "behavior": "behaviour", "behaviors": "behaviours",
    "behavioral": "behavioural", "behaviorally": "behaviourally",
    "behaviorism": "behaviourism", "behaviorist": "behaviourist",
    "behaviorists": "behaviourists", "misbehavior": "misbehaviour",
    "humor": "humour", "humors": "humours", "humored": "humoured",
    "humoring": "humouring", "humorless": "humourless",
    "flavor": "flavour", "flavors": "flavours", "flavored": "flavoured",
    "flavoring": "flavouring", "flavorings": "flavourings",
    "flavorful": "flavourful", "flavorless": "flavourless",
    "harbor": "harbour", "harbors": "harbours", "harbored": "harboured",
    "harboring": "harbouring", "harbormaster": "harbourmaster",
    "vigor": "vigour",
    "rumor": "rumour", "rumors": "rumours", "rumored": "rumoured",
    "tumor": "tumour", "tumors": "tumours",
    "armor": "armour", "armored": "armoured", "armorer": "armourer",
    "armoring": "armouring", "armory": "armoury", "armories": "armouries",
    "valor": "valour", "savior": "saviour", "saviors": "saviours",
    "demeanor": "demeanour",
    "endeavor": "endeavour", "endeavors": "endeavours",
    "endeavored": "endeavoured", "endeavoring": "endeavouring",
    "odor": "odour", "odors": "odours", "odorless": "odourless",
    "parlor": "parlour", "parlors": "parlours",
    "rancor": "rancour",
    "rigor": "rigour", "rigors": "rigours",
    "savor": "savour", "savors": "savours", "savored": "savoured",
    "savoring": "savouring", "savory": "savoury", "unsavory": "unsavoury",
    "splendor": "splendour", "succor": "succour",
    "vapor": "vapour", "vapors": "vapours",
    "ardor": "ardour",
    "clamor": "clamour", "clamors": "clamours", "clamored": "clamoured",
    "clamoring": "clamouring",
    "candor": "candour", "fervor": "fervour",
    "glamor": "glamour",
    "enamor": "enamour", "enamored": "enamoured",
    "arbor": "arbour", "arbors": "arbours",

    # -er → -re（meter/meters 因“仪表”义保留为 meter，不自动转换）
    "center": "centre", "centers": "centres", "centered": "centred",
    "centering": "centring", "recenter": "recentre",
    "recentered": "recentred", "recentering": "recentring",
    "centerpiece": "centrepiece", "centerpieces": "centrepieces",
    "centerboard": "centreboard", "centerfold": "centrefold",
    "epicenter": "epicentre", "epicenters": "epicentres",
    "theater": "theatre", "theaters": "theatres",
    "theatergoer": "theatregoer", "theatergoers": "theatregoers",
    "amphitheater": "amphitheatre", "amphitheaters": "amphitheatres",
    "kilometer": "kilometre", "kilometers": "kilometres",
    "centimeter": "centimetre", "centimeters": "centimetres",
    "millimeter": "millimetre", "millimeters": "millimetres",
    "decimeter": "decimetre", "decimeters": "decimetres",
    "nanometer": "nanometre", "nanometers": "nanometres",
    "liter": "litre", "liters": "litres",
    "milliliter": "millilitre", "milliliters": "millilitres",
    "centiliter": "centilitre", "centiliters": "centilitres",
    "deciliter": "decilitre", "deciliters": "decilitres",
    "fiber": "fibre", "fibers": "fibres",
    "fiberglass": "fibreglass", "fiberboard": "fibreboard",
    "caliber": "calibre", "calibers": "calibres",
    "somber": "sombre", "somberly": "sombrely",
    "luster": "lustre", "lackluster": "lacklustre",
    "specter": "spectre", "specters": "spectres",
    "meager": "meagre", "meagerly": "meagrely",
    "saber": "sabre", "sabers": "sabres",
    "scepter": "sceptre", "scepters": "sceptres",
    "sepulcher": "sepulchre", "sepulchers": "sepulchres",

    # -ense → -ence（defensive/offensive/pretentious 英美同形，不映射）
    "defense": "defence", "defenses": "defences",
    "defenseless": "defenceless",
    "offense": "offence", "offenses": "offences",
    "pretense": "pretence", "pretenses": "pretences",

    # -og → -ogue
    "catalog": "catalogue", "catalogs": "catalogues",
    "cataloged": "catalogued", "cataloging": "cataloguing",
    "cataloger": "cataloguer", "catalogers": "cataloguers",
    "dialog": "dialogue", "dialogs": "dialogues",
    "analog": "analogue", "analogs": "analogues",
    "prolog": "prologue", "prologs": "prologues",
    "epilog": "epilogue", "epilogs": "epilogues",
    "travelog": "travelogue", "travelogs": "travelogues",
    "monolog": "monologue", "monologs": "monologues",

    # 单 l → 双 l（travel/cancel/label… 等派生）
    "traveled": "travelled", "traveling": "travelling",
    "traveler": "traveller", "travelers": "travellers",
    "canceled": "cancelled", "canceling": "cancelling",
    "cancelation": "cancellation", "cancelations": "cancellations",
    "labeled": "labelled", "labeling": "labelling",
    "unlabeled": "unlabelled",
    "modeled": "modelled", "modeling": "modelling",
    "modeler": "modeller", "modelers": "modellers",
    "remodeled": "remodelled", "remodeling": "remodelling",
    "signaled": "signalled", "signaling": "signalling",
    "leveled": "levelled", "leveling": "levelling",
    "marveled": "marvelled", "marveling": "marvelling",
    "marvelous": "marvellous", "marvelously": "marvellously",
    "equaled": "equalled", "equaling": "equalling",
    "unequaled": "unequalled",
    "totaled": "totalled", "totaling": "totalling",
    "counseled": "counselled", "counseling": "counselling",
    "counselor": "counsellor", "counselors": "counsellors",
    "fueled": "fuelled", "fueling": "fuelling",
    "refueled": "refuelled", "refueling": "refuelling",
    "quarreled": "quarrelled", "quarreling": "quarrelling",
    "channeled": "channelled", "channeling": "channelling",
    "paneled": "panelled", "paneling": "panelling",
    "panelist": "panellist", "panelists": "panellists",
    "pedaled": "pedalled", "pedaling": "pedalling",
    "penciled": "pencilled", "penciling": "pencilling",
    "shoveled": "shovelled", "shoveling": "shovelling",
    "snorkeled": "snorkelled", "snorkeling": "snorkelling",
    "tunneled": "tunnelled", "tunneling": "tunnelling",
    "yodeled": "yodelled", "yodeling": "yodelling",
    "initialed": "initialled", "initialing": "initialling",
    "spiraled": "spiralled", "spiraling": "spiralling",
    "barreled": "barrelled", "barreling": "barrelling",
    "dialed": "dialled", "dialing": "dialling",
    "rivaled": "rivalled", "rivaling": "rivalling",
    "unrivaled": "unrivalled",
    "dueling": "duelling", "dueled": "duelled",
    "duelist": "duellist", "duelists": "duellists",
    "beveled": "bevelled", "beveling": "bevelling",
    "chiseled": "chiselled", "chiseling": "chiselling",
    "disheveled": "dishevelled",
    "groveled": "grovelled", "groveling": "grovelling",
    "jeweled": "jewelled",
    "libeled": "libelled", "libeling": "libelling",
    "libelous": "libellous",
    "medalist": "medallist", "medalists": "medallists",
    "reveled": "revelled", "reveling": "revelling",
    "reveler": "reveller", "revelers": "revellers",
    "shriveled": "shrivelled", "shriveling": "shrivelling",
    "swiveled": "swivelled", "swiveling": "swivelling",
    "toweled": "towelled", "toweling": "towelling",
    "unraveled": "unravelled", "unraveling": "unravelling",
    "woolen": "woollen", "woolens": "woollens",

    # 单 p → 双 p
    "worshiped": "worshipped", "worshiping": "worshipping",
    "worshiper": "worshipper", "worshipers": "worshippers",
    "kidnaped": "kidnapped", "kidnaping": "kidnapping",

    # -ll- → -l- 及其它词尾
    "appall": "appal", "appalls": "appals",
    "distill": "distil", "distills": "distils",
    "enroll": "enrol", "enrolls": "enrols",
    "enrollment": "enrolment", "enrollments": "enrolments",
    "enthrall": "enthral", "enthralls": "enthrals",
    "fulfill": "fulfil", "fulfills": "fulfils",
    "fulfillment": "fulfilment",
    "instill": "instil", "instills": "instils",
    "installment": "instalment", "installments": "instalments",
    "skillful": "skilful", "skillfully": "skilfully",
    "skillfulness": "skilfulness",
    "willful": "wilful", "willfully": "wilfully",
    "willfulness": "wilfulness",

    # e → ae/oe（医学与学术常见词）
    "ameba": "amoeba", "amebas": "amoebas",
    "anemia": "anaemia", "anemic": "anaemic",
    "archeology": "archaeology", "archeological": "archaeological",
    "archeologically": "archaeologically",
    "archeologist": "archaeologist", "archeologists": "archaeologists",
    "cesarean": "caesarean", "cesareans": "caesareans",
    "diarrhea": "diarrhoea",
    "edema": "oedema",
    "encyclopedia": "encyclopaedia", "encyclopedias": "encyclopaedias",
    "esophagus": "oesophagus", "esophagi": "oesophagi",
    "esophageal": "oesophageal",
    "estrogen": "oestrogen",
    "fetus": "foetus", "fetuses": "foetuses", "fetal": "foetal",
    "gynecology": "gynaecology", "gynecological": "gynaecological",
    "gynecologist": "gynaecologist", "gynecologists": "gynaecologists",
    "hematology": "haematology",
    "hemoglobin": "haemoglobin",
    "hemophilia": "haemophilia", "hemophiliac": "haemophiliac",
    "hemorrhage": "haemorrhage", "hemorrhages": "haemorrhages",
    "hemorrhaged": "haemorrhaged", "hemorrhaging": "haemorrhaging",
    "leukemia": "leukaemia",
    "orthopedic": "orthopaedic", "orthopedics": "orthopaedics",
    "orthopedist": "orthopaedist", "orthopedists": "orthopaedists",
    "paleolithic": "palaeolithic",
    "paleontology": "palaeontology", "paleontological": "palaeontological",
    "paleontologist": "palaeontologist", "paleontologists": "palaeontologists",
    "pediatric": "paediatric", "pediatrics": "paediatrics",
    "pediatrician": "paediatrician", "pediatricians": "paediatricians",

    # 其它独立拼写差异
    "gray": "grey", "grays": "greys", "grayed": "greyed",
    "graying": "greying", "grayish": "greyish",
    "aluminum": "aluminium",
    "donut": "doughnut", "donuts": "doughnuts",
    "mustache": "moustache", "mustaches": "moustaches",
    "pajama": "pyjama", "pajamas": "pyjamas",
    "ax": "axe",
    "mold": "mould", "molds": "moulds", "molded": "moulded",
    "molding": "moulding", "moldings": "mouldings", "moldy": "mouldy",
    "molt": "moult", "molts": "moults", "molted": "moulted",
    "molting": "moulting",
    "smolder": "smoulder", "smolders": "smoulders",
    "smoldered": "smouldered", "smoldering": "smouldering",
    "skeptic": "sceptic", "skeptics": "sceptics",
    "skeptical": "sceptical", "skeptically": "sceptically",
    "skepticism": "scepticism",
    "aging": "ageing",
    "judgment": "judgement", "judgments": "judgements",
    "acknowledgment": "acknowledgement",
    "acknowledgments": "acknowledgements",
    "abridgment": "abridgement",
    "lodgment": "lodgement",
    "airplane": "aeroplane", "airplanes": "aeroplanes",
    "plow": "plough", "plows": "ploughs", "plowed": "ploughed",
    "plowing": "ploughing", "plowman": "ploughman",
    "plowshare": "ploughshare",
    "artifact": "artefact", "artifacts": "artefacts",
    "caliper": "calliper", "calipers": "callipers",
    "caldron": "cauldron", "caldrons": "cauldrons",
    "cozy": "cosy", "cozier": "cosier", "coziest": "cosiest",
    "cozily": "cosily", "coziness": "cosiness",
    "jeweler": "jeweller", "jewelers": "jewellers",
    "jewelry": "jewellery",
    "licorice": "liquorice",
    "maneuver": "manoeuvre", "maneuvers": "manoeuvres",
    "maneuvered": "manoeuvred", "maneuvering": "manoeuvring",
    "maneuverable": "manoeuvrable", "maneuverability": "manoeuvrability",
    "mollusk": "mollusc", "mollusks": "molluscs",
    "omelet": "omelette", "omelets": "omelettes",
    "specialty": "speciality", "specialties": "specialities",
    "yogurt": "yoghurt", "yogurts": "yoghurts",
})

_TOKEN_RE = re.compile(r"[A-Za-z]+")


def to_british(text: str) -> str:
    """逐词把美式拼写替换为英式；保留大小写，未收录词原样保留。"""
    if not text:
        return text

    def _repl(m: re.Match) -> str:
        tok = m.group(0)
        uk = US_TO_UK.get(tok.lower())
        if uk is None:
            return tok
        if tok.isupper():
            return uk.upper()
        if tok[0].isupper():
            return uk.capitalize()
        return uk

    return _TOKEN_RE.sub(_repl, text)


def find_us(text: str) -> list[str]:
    """返回 text 中出现的美式拼写词（原样、按出现顺序、去重）。"""
    if not text:
        return []
    seen: dict[str, None] = {}
    for m in _TOKEN_RE.finditer(text):
        tok = m.group(0)
        if tok.lower() in US_TO_UK:
            seen.setdefault(tok, None)
    return list(seen)
