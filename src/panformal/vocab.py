"""Every IRI panformal mints or relies on. Change the domain here and nowhere else.

The profile terms are defined in docs/PROFILE.md and docs/profile/profile.ttl.
"""

DOMAIN = "https://w3id.org/panformal/"

PROFILE_VERSION = "0.1"
PROFILE = f"{DOMAIN}ns/profile"
PROFILE_NS = f"{PROFILE}#"
PROFILE_VERSION_IRI = f"{PROFILE}/{PROFILE_VERSION}"
READING_BASE = f"{DOMAIN}readings/"

# The $id of the JSON Schema of the `json` format, the profile's content as JSON (D15).
JSON_SCHEMA_ID = f"{PROFILE}/{PROFILE_VERSION}/panformal.schema.json"

# The profile's own terms (docs/PROFILE.md, section 12).
DOCUMENT = f"{PROFILE_NS}Document"
PRIMARY_SOURCE = f"{PROFILE_NS}PrimarySource"
PRIMARY_READING = f"{PROFILE_NS}PrimaryReading"
INFERRED = f"{PROFILE_NS}Inferred"
JUDGEMENT = f"{PROFILE_NS}Judgement"
CLOSED = f"{PROFILE_NS}closed"
# A rule closed only where its scope holds (PROFILE.md 6.1).
CLOSED_IN_SCOPE = f"{PROFILE_NS}closedInScope"
# An exclusive disjunction lowered to (Or ...) and pairwise Neg(And ...) (PROFILE.md 5.2).
EXCLUSIVE_OR = f"{PROFILE_NS}exclusiveOr"
DERIVED_BASE = f"{PROFILE_NS}derivedBase"
HOLDS = f"{PROFILE_NS}holds"
# How a statement ended (PROFILE.md 5.3), by model name.
OUTCOMES = {
    "performed": f"{PROFILE_NS}performed",
    "expired": f"{PROFILE_NS}expired",
    "breached": f"{PROFILE_NS}breached",
}
STANDARD = f"{PROFILE_NS}standard"
COMPARATOR = f"{PROFILE_NS}comparator"
QUALIFIER = f"{PROFILE_NS}qualifier"
BEARER = f"{PROFILE_NS}bearer"
AUXILIARY_PARTY = f"{PROFILE_NS}auxiliaryParty"
# What a constitutive head atom says of a presumption (PROFILE.md 7.1), by model name.
PRESUMPTION = f"{PROFILE_NS}presumption"
PRESUMPTIONS = {
    "rebuttable": f"{PROFILE_NS}rebuttable",
    "conclusive": f"{PROFILE_NS}conclusive",
    "unstated": f"{PROFILE_NS}unstated",
}
BURDEN = f"{PROFILE_NS}burden"
UNIT_WORKING_DAY = f"{PROFILE_NS}unitWorkingDay"
# The name of the variable that stands for one occurrence of a statement's action, so
# that its time items speak of that occurrence (PROFILE.md 7.2). Not an IRI.
OCCURRENCE = "occurrence"
# Time item kinds, by model name. `from_date` is `fromDate` in the profile.
TIME_KINDS = {
    "deadline": f"{PROFILE_NS}deadline",
    "period": f"{PROFILE_NS}period",
    "recurring": f"{PROFILE_NS}recurring",
    "from_date": f"{PROFILE_NS}fromDate",
    "until": f"{PROFILE_NS}until",
}
# UK territorial extents. legislation.gov.uk writes them as strings ("E+W") and has
# no IRIs for them, so the profile names each one it needs.
EXTENTS = {
    "E+W": f"{PROFILE_NS}extentEW",
    "E+W+S": f"{PROFILE_NS}extentEWS",
    "E+W+S+N.I.": f"{PROFILE_NS}extentEWSNI",
}

# Terms of other vocabularies the profile reuses.
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
DCTERMS = "http://purl.org/dc/terms/"
ELI = "http://data.europa.eu/eli/ontology#"
TIME = "http://www.w3.org/2006/time#"
LRML_VOCAB = "http://docs.oasis-open.org/legalruleml/ns/v1.0/vocab#"

RDF_TYPE = f"{RDF}type"
LABEL = f"{RDFS}label"
SUB_CLASS_OF = f"{RDFS}subClassOf"
IS_DEFINED_BY = f"{RDFS}isDefinedBy"
CONFORMS_TO = f"{DCTERMS}conformsTo"
TITLE = f"{DCTERMS}title"
LANGUAGE = f"{DCTERMS}language"
VERSION_DATE = f"{ELI}version_date"
HAS_DURATION = f"{TIME}hasDuration"
DURATION = f"{TIME}Duration"
NUMERIC_DURATION = f"{TIME}numericDuration"
UNIT_TYPE = f"{TIME}unitType"
HAS_BEGINNING = f"{TIME}hasBeginning"
# Which of several events a period runs from (PROFILE.md 7.3), by model name.
BEGINNINGS = f"{PROFILE_NS}beginnings"
BEGINNING_OPS = {"latest": f"{PROFILE_NS}latest", "earliest": f"{PROFILE_NS}earliest"}
IN_XSD_DATE = f"{TIME}inXSDDate"
UNITS = {
    "hour": f"{TIME}unitHour",
    "day": f"{TIME}unitDay",
    "working_day": UNIT_WORKING_DAY,
    "week": f"{TIME}unitWeek",
    "month": f"{TIME}unitMonth",
    "year": f"{TIME}unitYear",
}
# The acts that say how a period is counted, by the model's short name.
CONVENTIONS = {
    "eu-1182-71": "http://data.europa.eu/eli/reg/1971/1182/oj",
    "uk-interpretation-act-1978": "http://www.legislation.gov.uk/id/ukpga/1978/30",
}
APPLICABLE = f"{LRML_VOCAB}Applicable"
STARTS = f"{LRML_VOCAB}Starts"
ENDS = f"{LRML_VOCAB}Ends"
TEXT_QUOTE_SELECTOR = "TextQuoteSelector"
