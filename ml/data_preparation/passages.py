"""Select complete, page-local prose. Ignore tables, attribution blocks and legal schedules."""

import re
from pathlib import Path

from pypdf import PdfReader

from backend.app.services.document_processing.text_cleaner import REDACTIONS, has_instruction

PAGES = {
    "method.pdf": [
        14,
        15,
        17,
        18,
        20,
        21,
        22,
        23,
        24,
        26,
        27,
        34,
        36,
        38,
        40,
        43,
        44,
        46,
        47,
        48,
        49,
        50,
        51,
        63,
        65,
        71,
        78,
        90,
        91,
        92,
        96,
        116,
        120,
        122,
        123,
        127,
    ],
    "reporting.pdf": [
        10,
        11,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        21,
        22,
        43,
        59,
        60,
        61,
        62,
        64,
        65,
        67,
        68,
        69,
        70,
        71,
        72,
        73,
        74,
        76,
        77,
        80,
        81,
        83,
        86,
        88,
        89,
        91,
        92,
    ],
}

# Anchors identify exact passages. Only the questions are authored.
QUESTIONS = {
    "method.pdf": {
        14: [
            (
                "Greenhouse gases (GHGs)",
                "Besides estimating emissions from activity data, how can GHGs be measured?",
            ),
            (
                "These conversion factors allow",
                "Which kinds of activities can conversion factors cover?",
            ),
            ("For instance, a conversion", "Give an example of applying a factor to heating oil."),
            ("Scope 1 (direct)", "How does the methodology define direct emissions?"),
            (
                "Examples of Scope 1",
                "Which controlled industrial activities are examples of direct emissions?",
            ),
            (
                "Scope 2 (energy indirect)",
                "Which energy purchases are included in the energy indirect category?",
            ),
            (
                "Scope 3 (other indirect)",
                "How do other indirect emissions differ from energy indirect emissions?",
            ),
            (
                "Deciding if emissions",
                "Why might the same factory be classified differently by two reporters?",
            ),
            (
                "Examples of Scope 3 emissions are business travel",
                "Give examples of indirect activities in the third emissions scope.",
            ),
        ],
        20: [
            (
                "The fuels conversion factors",
                "When are the primary fuel factors applicable to a facility?",
            ),
            (
                "The fuel properties can",
                "Which characteristics of common fuels can the fuel properties sheet provide?",
            ),
            (
                "The CO2 emissions factors are based on the",
                "What combustion assumption allows the same carbon dioxide factor to be used across applications?",
            ),
        ],
        21: [
            (
                "There are three tables in the 2025 GHG",
                "How are the fuel conversion tables organised by physical state?",
            ),
        ],
        26: [
            (
                "UK electricity conversion factors",
                "For which sites should the UK electricity factors be applied?",
            ),
            (
                "The conversion factors for electricity",
                "Are transmission losses included in the purchased grid electricity factors?",
            ),
            (
                "Conversion factors for transmission",
                "How should electricity transmission and distribution losses be reported?",
            ),
        ],
        36: [
            (
                "No statistics are available that would allow the",
                "Why is there no national average for non-CHP heat supply in the UK method?",
            ),
        ],
        43: [
            (
                "Refrigerant and process conversion factors should",
                "Which leaks and releases should use refrigerant and process factors?",
            ),
        ],
        47: [
            (
                "The methodology for calculating average conversion factors for",
                "How does the passenger car method account for real driving conditions?",
            ),
            (
                "From 2017 there has been a phased transition",
                "How did WLTP testing replace earlier vehicle testing in the methodology?",
            ),
        ],
        48: [
            (
                "Counts of vehicles were extracted from the 2021",
                "How were vehicle counts grouped in the 2021 ANPR data?",
            ),
        ],
        49: [
            (
                "Uplifts in this table are only for petrol,",
                "Do the reported vehicle uplifts extend to plug-in hybrids?",
            ),
        ],
        91: [
            (
                "For freighting goods, conversion factors are provided per",
                "What activity unit should a freight transport log use for goods?",
            ),
        ],
        96: [
            (
                "Freight, including mail, are transported by two types",
                "Can passenger aircraft also transport freight in this methodology?",
            ),
        ],
        116: [
            (
                "However, the overseas electricity factors have not been",
                "Why did the methodology stop including overseas electricity factors?",
            ),
        ],
        122: [
            (
                "The emissions attributed to the company which generates",
                "Where does waste collection accounting end for the waste generator?",
            ),
        ],
        123: [
            (
                "Whilst the factors are",
                "Can accounting factors alone justify the choice of a waste management option?",
            ),
            (
                "All figures expressed",
                "Which units does the methodology use for material consumption figures?",
            ),
            (
                "The information for material",
                "Why are material consumption and disposal listed separately?",
            ),
        ],
    },
    "reporting.pdf": {
        11: [
            (
                "You should be clear",
                "What relationship between targets and regulations should be explained?",
            ),
            (
                "Your organisation has financial control over an operation",
                "What decision-making power establishes financial control over an operation?",
            ),
        ],
        12: [
            (
                "Reporting units should be selected to represent the",
                "At what level of detail should we define reporting units?",
            ),
        ],
        15: [
            (
                "You should explain if you are not reporting",
                "How should I disclose a missing region within my reporting boundary?",
            ),
        ],
        16: [
            (
                "Develop a plan or strategy",
                "How should environmental risk planning connect to business strategy?",
            ),
            (
                "Environmental impacts data can",
                "Which operational metrics can be used to normalize environmental impacts?",
            ),
            (
                "Normalised data can be particularly helpful in demonstrating",
                "How can a growing business demonstrate environmental improvements?",
            ),
        ],
        17: [
            (
                "If a ‘value of output’",
                "How should a value-of-output measure account for price changes?",
            ),
            (
                "While a single structural change might not have",
                "Could several small changes together justify a base year review?",
            ),
        ],
        18: [
            (
                "So you will need",
                "What determines whether a change triggers base year recalculation?",
            ),
            (
                "You may wish to recalculate",
                "Which historic periods might need recalculation after a major change?",
            ),
        ],
        19: [
            (
                "If it is not possible",
                "What if data for recalculation is unavailable during the reporting year?",
            ),
            (
                "It is important to obtain",
                "What leadership support is recommended when setting a target?",
            ),
            ("You should set a target date", "What should influence the choice of a target date?"),
            (
                "There is a reputational risk in disclosing misleading",
                "How can assurance address the risk of misleading disclosures?",
            ),
        ],
        43: [
            ("Intensity ratios compare", "What does an emissions intensity ratio compare?"),
        ],
        64: [
            (
                "Where your data reported for existing regulatory schemes",
                "Our regulatory data leaves out one gas. How should we cover that gap?",
            ),
            (
                "This net figure should be additional to your",
                "Can I replace gross emissions with a net figure in the report?",
            ),
        ],
        67: [
            (
                "By understanding your use of water you will",
                "How can understanding water use contribute to cost savings?",
            ),
            (
                "Simply ensuring that fixtures and fittings are water",
                "Suggest practical actions to reduce staff water consumption.",
            ),
            (
                "There are risks to businesses concerning water that",
                "What categories of business risk are associated with water?",
            ),
        ],
        68: [
            (
                "From the figures of your total volume of",
                "Which reuse and discharge details should accompany total water use?",
            ),
            (
                "If an exact figure cannot be given, estimation",
                "What approach can estimate water flows when an exact figure is unavailable?",
            ),
            (
                "If you have made any investment into technologies",
                "Which investments and targets can I mention when reporting water efficiency?",
            ),
        ],
        69: [
            (
                "If you are presenting data that is normalized",
                "What explanation should accompany normalized water data?",
            ),
            (
                "With the globalisation of supply chains you may",
                "Where could water scarcity risks arise for an international company?",
            ),
        ],
        70: [
            (
                "When recording your water usage",
                "Which geographical risks should be identified in the water supply chain?",
            ),
            (
                "A good starting place",
                "What is a useful starting point when asking suppliers about water management?",
            ),
            (
                "For your supply chain, it may not be",
                "Can we always quantify supply chain water impacts?",
            ),
        ],
        71: [
            (
                "Resource efficiency measures, even basic ones such as",
                "Give simple examples of resource efficiency measures in an office.",
            ),
            (
                "Making changes in your supply chain could produce",
                "How can changing product design reduce waste in a supply chain?",
            ),
        ],
        72: [
            (
                "If you have a contract",
                "Which waste records might a contracted waste management company supply?",
            ),
            ("If you don’t use", "How can waste be measured without a contractor?"),
            (
                "You will need to start measuring your waste",
                "Why start measuring a previously untracked waste stream?",
            ),
            (
                "If the waste is sorted prior to collection",
                "How can sorting waste improve the granularity of reported data?",
            ),
        ],
        74: [
            (
                "These risks are caused by a combination of",
                "What factors can threaten the availability of critical materials?",
            ),
        ],
        76: [
            (
                "For your operations to be as resource efficient",
                "What should an operational resource efficiency strategy examine?",
            ),
            (
                "By identifying business critical materials and those that",
                "Why identify the materials our business depends on most?",
            ),
            (
                "With biomass being increasingly used as a renewable",
                "How might cultivating biomass for energy affect biodiversity?",
            ),
        ],
        86: [
            (
                "Indirect impacts can arise from activities carried out",
                "Where might indirect impacts on ecosystems arise?",
            ),
            (
                "Indirect impacts may be difficult to predict and",
                "Why consider indirect biodiversity impacts even if forecasting them is difficult?",
            ),
        ],
        89: [
            (
                "There is potential for employing biodiversity indicators (which",
                "When could biodiversity measures serve as proxies for ecosystem services?",
            ),
            (
                "If using a tool, report which one and",
                "Which details should accompany use of an ecosystem assessment tool?",
            ),
        ],
        91: [
            (
                "Therefore a company may have financial control over",
                "Is majority ownership essential for financial control?",
            ),
        ],
        92: [
            (
                "An organisation has operational control",
                "How can a parent or subsidiary determine operational control?",
            ),
        ],
    },
}


def unsafe(text: str) -> bool:
    return bool(has_instruction(text) or any(p.search(text) for p in REDACTIONS.values()))


def sentence(text: str, anchor: str) -> str:
    start = text.index(anchor)
    end = re.search(r"\.(?= (?:[A-Z0-9]|[abc]\)|•)|$)", text[start:])
    if not end:
        raise ValueError(f"Incomplete source sentence at {anchor}")
    return text[start : start + end.end()]


def prose(text: str) -> list[str]:
    # Split only at sentence ends, keeping e.g. and similar abbreviations intact.
    sentences = re.split(r"(?<=\.) (?=[A-Z0-9•])", text)
    noise = re.compile(
        r"https?://|www\.|[©®•]|\.{2,}|\w\.\d|\bTable \d|Figure \d|"
        r"Government greenhouse gas conversion factors for company|[A-Za-z]\d{2}\b|"
        r"\bet al\.|\b[b-z] [a-z]{2,}\b|\b(?:Action|Step|Chapter|Section) \w+[:.]|"
        r"\byo ur\b|\? |\)\d|\. [a-z]\.$|\b\w+[a-z]\d+\b|\b[A-Z]{3,},\d+|"
        r"^(?:What to measure|Why this matters|Recommended supporting|Raw Materials Extraction|"
        r"The table below|Climate Change Reporting Framework|Environmental Management Systems)"
    )
    return [
        s
        for s in sentences
        if 80 <= len(s) <= 500
        and re.match(r"^(?:[A-Z][a-z]|A [a-z])", s)
        and s.endswith(".")
        and not unsafe(s)
        and not noise.search(s)
        and s.count("(") == s.count(")")
    ]


def extract(root: Path):
    pages = {}
    pairs = []
    passages = []
    seen = set()
    for name, numbers in PAGES.items():
        reader = PdfReader(root / name)
        for page in numbers:
            text = " ".join(reader.pages[page - 1].extract_text().split())
            pages[name, page] = text
            for anchor, question in QUESTIONS[name].get(page, []):
                answer = sentence(text, anchor)
                if unsafe(answer) or not 35 <= len(answer) <= 520:
                    raise ValueError(f"Review {name} page {page}: {anchor}")
                pairs.append(
                    dict(
                        source_file=name,
                        page=page,
                        question=question,
                        answer=answer,
                        quote=answer,
                        task="guidance",
                    )
                )
            for s in prose(text):
                key = "".join(s.casefold().split())
                if key not in seen:
                    passages.append(dict(source_file=name, page=page, text=s))
                    seen.add(key)
    return passages, pairs, pages
