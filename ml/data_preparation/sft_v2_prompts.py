"""Authored prompts keyed to passage and sentence offsets in the pinned CPT archive.

The second question requests a related detail absent from that single sentence.
These are preparation prompts only. No benchmark cases belong here.
"""

EXTRA = {
    (778, 0): (
        "How is water intensity expressed in the disclosure?",
        "Which exchange rate is prescribed for the water intensity denominator?",
    ),
    (123, 4): (
        "What makes an area water stressed?",
        "What numeric cutoff defines a water stress emergency?",
    ),
    (18, 0): (
        "How should biomass methane and nitrous oxide be treated in the inventory?",
        "What methane emission factor is specified for wood pellets?",
    ),
    (933, 1): (
        "What powers do competent authorities need under this regulation?",
        "Which court hears appeals against an investigation?",
    ),
    (251, 0): (
        "Do the aviation factors include international routes entirely outside the UK?",
        "Which cabin classes are used to split the non-UK flight factors?",
    ),
    (236, 0): (
        "At what stages can fire suppression devices cause emissions?",
        "How many kilograms of HFC are released per extinguisher?",
    ),
    (146, 5): (
        "Why choose a recent base year?",
        "What is the maximum permissible age of the base year?",
    ),
    (116, 2): (
        "Which example waste fuels have factors in the GHG Emission Factors Hub?",
        "What numerical factor does the hub assign to used oil?",
    ),
    (828, 4): (
        "Do investigations still in progress count as confirmed labour incidents?",
        "How many days are allowed for a forced labour investigation?",
    ),
    (104, 0): (
        "Whose information needs should the reporting tool meet?",
        "How often must the tool send investor updates?",
    ),
    (24, 0): (
        "Once we know the boundary, what units should we identify?",
        "Which subsidiaries were left outside our boundary?",
    ),
    (233, 4): (
        "What risk arises when one fuel is used for stationary and mobile sources?",
        "How many litres went to mobile sources last quarter?",
    ),
    (239, 3): (
        "What is most US motor gasoline blended from?",
        "What is the exact ethanol percentage of our gasoline delivery?",
    ),
    (698, 1): (
        "Under what circumstances can statutory auditors be dismissed?",
        "How much notice must a dismissed audit firm receive?",
    ),
    (634, 3): (
        "Can a company offer remediation when only its partner caused the impact?",
        "What is the maximum remediation payment to a partner?",
    ),
    (220, 4): (
        "Should I use the reference range or the installed equipment capacity?",
        "What capacity is printed on our compressor nameplate?",
    ),
    (879, 2): (
        "Does participation in an industry initiative alone satisfy worker consultation?",
        "Which union attended the consultation?",
    ),
    (792, 0): (
        "Which two aspects of energy use must the undertaking describe?",
        "What percentage of the undertaking's energy was renewable?",
    ),
    (234, 1): (
        "When might equipment work lead to refrigerant releases?",
        "Which refrigerant recovery machine is recommended?",
    ),
    (523, 0): (
        "Where should I look for materials efficiency and waste reporting guidance?",
        "Who authored the chapter on waste?",
    ),
    (677, 3): (
        "Who must actively participate in the statutory audit?",
        "How many hours must each audit partner work?",
    ),
    (309, 0): (
        "How does the record define direct Scope 1 emissions?",
        "What is the entity's Scope 1 total in tonnes?",
    ),
    (1077, 2): (
        "How are impact and financial materiality assessments connected?",
        "Which weighting percentage is assigned to financial materiality?",
    ),
    (859, 2): (
        "What dimensions can be used to describe the nature and duration of impacts?",
        "What precise time interval counts as medium term?",
    ),
    (1382, 2): (
        "What must pay structures ensure for work of equal value?",
        "What fine applies if the pay structure fails this requirement?",
    ),
    (1179, 3): (
        "What should the organization include at the operational level?",
        "Which specific plant contributed most to the operational inventory?",
    ),
    (1403, 1): (
        "What topics do sector-specific standards cover?",
        "What is the publication date of the banking sector standard?",
    ),
    (1242, 0): (
        "What needs explaining alongside normalised data?",
        "Which particular ratio did the warehouse use to normalise data?",
    ),
    (1238, 0): (
        "Does the cited protocol chapter give a materiality threshold for emissions reporting?",
        "Which year was this protocol chapter revised?",
    ),
    (1209, 0): (
        "How are hotel types combined in these factors?",
        "How many hotels were surveyed for the factors?",
    ),
    (1394, 0): (
        "Who receives the workers' representatives' opinion when applicable?",
        "What deadline applies to forwarding the workers' opinion?",
    ),
    (1357, 0): (
        "How can topical ESRS requirements relate to ESRS 2?",
        "How many pages are in the topical ESRS appendix?",
    ),
}

# Preserve the position of the reviewed guidance rows in the checksum-pinned V1 pack.
CROSS = {
    "train": [
        (3, 105),
        (4, 92),
        (5, 106),
        (5, 75),
        (6, 105),
        (8, 106),
        (9, 92),
        (11, 93),
        (13, 98),
        (14, 75),
        (15, 99),
        (24, 110),
        (27, 107),
        (31, 72),
        (38, 79),
        (40, 81),
        (43, 112),
        (44, 113),
        (45, 114),
        (46, 115),
        (48, 112),
        (50, 114),
        (54, 108),
        (55, 109),
        (56, 111),
        (57, 110),
        (59, 107),
        (60, 108),
        (62, 73),
        (64, 76),
        (65, 76),
        (70, 29),
        (71, 30),
        (74, 102),
        (75, 98),
        (77, 87),
        (80, 40),
        (92, 105),
        (94, 9),
        (97, 106),
        (103, 74),
        (104, 34),
        (107, 73),
    ],
    "validation": [(0, 9), (3, 5), (7, 5), (8, 9), (10, 11), (11, 13)],
}
