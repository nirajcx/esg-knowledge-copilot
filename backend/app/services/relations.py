"""Resolve narrow domain relationships from explicit statements in the eligible library."""

import re
from collections import defaultdict

from .facts import CAUTION, ConflictingFacts, concepts

EXCEPTIONS = re.compile(r"\b(?:unless|except(?:ion|ions)?|superseded|draft|obsolete)\b", re.I)


def sentences(text):
    # A list can contain separate scope definitions. Keep each definition intact.
    for part in re.split(r"(?<=[.!?])\s+|[•]", " ".join(text.split())):
        if part and len(part) < 620:
            yield part.strip()


def unique_answer(matches):
    """Require agreement across matching statements. Prefer the shortest complete proof."""
    groups = defaultdict(list)
    for key, answer, sources in matches:
        groups[key.casefold()].append((answer, sources))
    if len(groups) > 1:
        raise ConflictingFacts
    if groups:
        return min(next(iter(groups.values())), key=lambda item: len(item[0]))
    return None


def scope_terms(text):
    text = re.sub(r"\bbusiness (?:flights?|trips?)\b", "business travel", text)
    text = re.sub(r"\b(?:third-party|third party)\b", "external", text)
    text = re.sub(r"\bnot (?:owned|controlled) or (?:owned|controlled)\b", "external", text)
    text = re.sub(r"\b(?:burned|burning|combustion|fired)\b", "combustion", text)
    text = re.sub(r"\b(?:owns?|controlled|controls)\b", "owned", text)
    text = re.sub(r"\b(?:purchase|acquired)\b", "purchased", text)
    return {(word.removesuffix("s") if len(word) > 3 else word) for word in concepts(text)}


def has_scope_exception(text):
    # A naming convention may have an exception that does not change classification.
    for clause in re.split(r"(?<=[.!?])\s+", " ".join(text.split())):
        if not EXCEPTIONS.search(clause):
            continue
        if re.match(
            r"the term .+? (?:is|will be) used .+? to refer to ", clause, re.I
        ) and not re.search(
            r"\b(?:scope|classif\w*|superseded|draft|obsolete|unless)\b", clause, re.I
        ):
            continue
        return True
    return False


def classification(q, sources):
    match = re.fullmatch(
        r"(?:(?:which|what) scope (?:normally |usually )?(?:includes?|covers?|contains?)|"
        r"how (?:do|should) we classify|where (?:do|does)) (.+?)(?: belong(?: in (?:a |the )?corporate inventory)?)?",
        q,
    )
    passive = None
    if not match:
        passive = re.fullmatch(r"how are (.+?) classified", q)
        if not passive:
            return
    subject_text = match[1] if match else passive[1]
    wanted = scope_terms(subject_text)
    fuels = {"gas", "oil", "diesel", "petrol"}
    fuel = wanted & fuels
    if "combustion" in wanted and "owned" in wanted:
        # Classify the equipment's combustion, without asserting a fuel-specific factor.
        wanted -= {"gas", "natural", "oil", "fuel", "diesel", "petrol"}
    if not passive and (
        len(wanted) < 2 or not wanted.intersection({"purchased", "owned", "external", "combustion"})
    ):
        return
    if passive and len(wanted) < 2:
        return
    for source in sources:
        for line in sentences(source.quote):
            if passive:
                p_hit = re.search(r"\bclassified (?:under|in|as) scope ([1-3])\b", line, re.I)
                if not p_hit or len(re.findall(r"\bscope [123]\b", line, re.I)) != 1:
                    continue
                if (
                    CAUTION.search(line.lower())
                    or has_scope_exception(source.quote)
                    or re.search(
                        r"\b(?:excluding|excludes?|except|if|may|might|example only)\b",
                        line.lower(),
                    )
                ):
                    continue
                if wanted <= scope_terms(line.lower()):
                    label = f"Scope {p_hit[1]}"
                    yield label, f"{label} applies to this activity. {line} [S1]", [source]
                continue
            definition = re.match(
                r"(?:Examples of )?scope ([1-3])(?: emissions?)?(?:\s*\([^)]*\))?(?::| (?:includes?|covers?|are|result|is)\b)",
                line,
                re.I,
            )
            if not definition or len(re.findall(r"\bscope [123]\b", line, re.I)) != 1:
                continue
            normalized = line.lower()
            if "external" in wanted:
                normalized = re.sub(r"\bnot owned or controlled\b", "external", normalized)
            if (
                CAUTION.search(normalized)
                or has_scope_exception(source.quote)
                or re.search(
                    r"\b(?:excluding|excludes?|except|if|may|might|example only)\b", normalized
                )
            ):
                continue
            support = scope_terms(normalized)
            if fuel and support & fuels and not fuel <= support:
                continue
            if "district" in wanted and "purchased" in wanted and "district" not in support:
                # A network qualifier needs its own bridge in the same passage.
                bridge = next(
                    (
                        s
                        for s in sentences(source.quote)
                        if "district" in s.lower()
                        and (wanted - {"district", "purchased"}) <= scope_terms(s.lower())
                        and re.search(r"\b(?:deliver|suppl|distribut)\w*", s, re.I)
                        and not CAUTION.search(s)
                    ),
                    None,
                )
                if not bridge:
                    continue
                support.add("district")
                line += " " + bridge
            if wanted <= support:
                label = f"Scope {definition[1]}"
                yield label, f"{label} applies to this activity. {line} [S1]", [source]


def identity(q, sources):
    match = re.fullmatch(
        r"(?:is|are) ([a-z][a-z -]{1,35}) (?:the same (?:gas|compound|substance) as|identical to) ([a-z][a-z -]{1,35})",
        q,
    )
    if not match or match[1] == match[2]:
        return
    for src in sources:
        for line in sentences(src.quote):
            if CAUTION.search(line):
                continue
            formulas = [
                re.search(rf"(?i:\b{re.escape(name)})\s*\(((?:[A-Z][a-z]?\d*)+)\)", line)
                for name in match.groups()
            ]
            if all(formulas) and formulas[0][1] != formulas[1][1]:
                first, second = formulas
                yield (
                    first[1] + "/" + second[1],
                    f"No. The source lists distinct formulas, {first[0]} and {second[0]}. [S1]",
                    [src],
                )


def definitions(q, sources):
    purpose = re.fullmatch(
        r"(?:what is the purpose of|why (?:use|choose)) (?:an? |the )?([a-z -]{3,50}?)(?: in (?:emissions|ghg|carbon) accounting)?",
        q,
    )
    measurement = re.fullmatch(
        r"(?:what|which) (?:quantity|volume|amount) should (?:we record|be recorded|be reported) for (?:a company's |our )?([a-z -]{3,50})",
        q,
    )
    boundary = re.fullmatch(
        r"(?:what|which) (?:stages|processes|activities) (?:does|do) (?:an? |the )?([a-z -]+?)(?: factors?)? (?:include|cover|account for)",
        q,
    )
    if not (purpose or measurement or boundary):
        return
    for src in sources:
        for line in sentences(src.quote):
            if purpose and not CAUTION.search(line):
                hit = re.match(
                    rf"(?:An? |The )?{re.escape(purpose[1])} (?:gives? .+? (?:which|to)|is used to|helps? (?:you )?|allows? .+? to) (.+)",
                    line,
                    re.I,
                )
                if hit and re.search(
                    r"\b(?:compar\w*|measur\w*|track\w*|assess\w*)\b", hit[1], re.I
                ):
                    yield line, f"Purpose of the {purpose[1]} — {line} [S1]", [src]
            if measurement:
                subject = measurement[1]
                hit = re.fullmatch(
                    r"(.+?) (?:must|should|shall) be reported as (.+?)\.", line, re.I
                )
                if not hit or CAUTION.search(line.split(", not ")[0]):
                    continue
                if subject == hit[1].lower():
                    yield line, f"Report {hit[2]}. {line} [S1]", [src]
                elif (
                    "water" in subject
                    and subject.replace("water ", "") == hit[1].lower()
                    and src.page
                ):
                    bridge = next(
                        (
                            s
                            for s in sources
                            if s.file_id == src.file_id
                            and s.sha256 == src.sha256
                            and s.page == src.page
                            and s != src
                            and re.search(r"volume of water abstracted", s.quote, re.I)
                        ),
                        None,
                    )
                    if bridge:
                        yield (
                            line,
                            f"For water abstraction [S1], report {hit[2]} [S2].",
                            [bridge, src],
                        )
            if (
                boundary
                and re.search(rf"\b{re.escape(boundary[1])}\b", line, re.I)
                and not CAUTION.search(line)
            ):
                direction = re.search(r"\b(upstream|downstream)\b", line, re.I)
                if not direction:
                    continue
                for related in sources:
                    if (
                        related.file_id != src.file_id
                        or related.sha256 != src.sha256
                        or related.page != src.page
                        or not src.page
                        or related == src
                    ):
                        continue
                    for detail in sentences(related.quote):
                        if (
                            re.match(
                                r"(?:They|These emissions) result from (?:the )?", detail, re.I
                            )
                            and "fuel lifecycle" in line.lower()
                            and "fuel" in detail.lower()
                            and re.search(r"\b(?:extraction|refining|processing)\b", detail, re.I)
                            and direction[1].lower() == "upstream"
                            and not CAUTION.search(detail)
                        ):
                            yield (
                                detail,
                                f"{direction[1].capitalize()} fuel lifecycle emissions. {line} [S1] {detail} [S2]",
                                [src, related],
                            )


def domain_answer(question, sources):
    q = " ".join(question.lower().split()).rstrip("?.!")
    if re.search(r"\b(?:and|or|except|never|not)\b|[;?]", q):
        return None
    for relation in (classification, identity, definitions, ratio_purpose):
        result = unique_answer(relation(q, sources))
        if result:
            return result
    return None


def ratio_purpose(q, sources):
    """Connect the requested numerator, denominator and explanation on a single page."""
    match = re.fullmatch(
        r"why (?:might|would|should) (?:a company|an organisation|we) (?:track|measure|report) (\w+) per (?:unit of )?(\w+)",
        q,
    )
    if not match:
        return
    numerator, denominator = match.groups()
    pages = defaultdict(list)
    for src in sources:
        if src.page and not CAUTION.search(src.quote):
            pages[src.file_id, src.sha256, src.page].append(src)
    for page in pages.values():

        def find_one(pattern, page=page):
            hits = [s for s in page if re.search(pattern, s.quote, re.I)]
            return hits[0] if len(hits) == 1 else None

        formula = find_one(rf"^(?=.*\b{numerator}\b).*?normali[sz]ed by dividing")
        basis = find_one(rf"normali[sz]ing factors? .+?\b{denominator}\b")
        reason = find_one(r"normali[sz]ed data (?:can be|is) [^.]*?helpful in ")
        if (
            not formula
            or not basis
            or not reason
            or len({s.passage_id for s in (formula, basis, reason)}) != 3
        ):
            continue
        purpose = re.search(r"helpful in ([^.]+)\.", reason.quote, re.I)
        if purpose:
            answer = (
                f"Dividing {numerator} by {denominator} normalizes the measure for activity [S1] [S2]. "
                f"This can help with {purpose[1]} [S3]."
            )
            yield answer, answer, [formula, basis, reason]
