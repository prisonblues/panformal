// Generated from panformal.vocab by rust/generate_vocab.py.
pub const DOMAIN: &str = "https://w3id.org/panformal/";
pub const PROFILE_VERSION: &str = "0.1";
pub const PROFILE: &str = "https://w3id.org/panformal/ns/profile";
pub const PROFILE_NS: &str = "https://w3id.org/panformal/ns/profile#";
pub const PROFILE_VERSION_IRI: &str = "https://w3id.org/panformal/ns/profile/0.1";
pub const READING_BASE: &str = "https://w3id.org/panformal/readings/";
pub const JSON_SCHEMA_ID: &str = "https://w3id.org/panformal/ns/profile/0.1/panformal.schema.json";
pub const DOCUMENT: &str = "https://w3id.org/panformal/ns/profile#Document";
pub const PRIMARY_SOURCE: &str = "https://w3id.org/panformal/ns/profile#PrimarySource";
pub const PRIMARY_READING: &str = "https://w3id.org/panformal/ns/profile#PrimaryReading";
pub const INFERRED: &str = "https://w3id.org/panformal/ns/profile#Inferred";
pub const JUDGEMENT: &str = "https://w3id.org/panformal/ns/profile#Judgement";
pub const CLOSED: &str = "https://w3id.org/panformal/ns/profile#closed";
pub const CLOSED_IN_SCOPE: &str = "https://w3id.org/panformal/ns/profile#closedInScope";
pub const EXCLUSIVE_OR: &str = "https://w3id.org/panformal/ns/profile#exclusiveOr";
pub const DERIVED_BASE: &str = "https://w3id.org/panformal/ns/profile#derivedBase";
pub const HOLDS: &str = "https://w3id.org/panformal/ns/profile#holds";
pub fn outcomes(name: &str) -> &'static str {
    match name {
        "performed" => "https://w3id.org/panformal/ns/profile#performed",
        "expired" => "https://w3id.org/panformal/ns/profile#expired",
        "breached" => "https://w3id.org/panformal/ns/profile#breached",
        _ => unreachable!("unknown vocabulary term {name}"),
    }
}
pub const STANDARD: &str = "https://w3id.org/panformal/ns/profile#standard";
pub const COMPARATOR: &str = "https://w3id.org/panformal/ns/profile#comparator";
pub const QUALIFIER: &str = "https://w3id.org/panformal/ns/profile#qualifier";
pub const BEARER: &str = "https://w3id.org/panformal/ns/profile#bearer";
pub const AUXILIARY_PARTY: &str = "https://w3id.org/panformal/ns/profile#auxiliaryParty";
pub const PRESUMPTION: &str = "https://w3id.org/panformal/ns/profile#presumption";
pub fn presumptions(name: &str) -> &'static str {
    match name {
        "rebuttable" => "https://w3id.org/panformal/ns/profile#rebuttable",
        "conclusive" => "https://w3id.org/panformal/ns/profile#conclusive",
        "unstated" => "https://w3id.org/panformal/ns/profile#unstated",
        _ => unreachable!("unknown vocabulary term {name}"),
    }
}
pub const BURDEN: &str = "https://w3id.org/panformal/ns/profile#burden";
pub const UNIT_WORKING_DAY: &str = "https://w3id.org/panformal/ns/profile#unitWorkingDay";
pub const OCCURRENCE: &str = "occurrence";
pub fn time_kinds(name: &str) -> &'static str {
    match name {
        "deadline" => "https://w3id.org/panformal/ns/profile#deadline",
        "period" => "https://w3id.org/panformal/ns/profile#period",
        "recurring" => "https://w3id.org/panformal/ns/profile#recurring",
        "from_date" => "https://w3id.org/panformal/ns/profile#fromDate",
        "until" => "https://w3id.org/panformal/ns/profile#until",
        _ => unreachable!("unknown vocabulary term {name}"),
    }
}
pub fn extents(name: &str) -> &'static str {
    match name {
        "E+W" => "https://w3id.org/panformal/ns/profile#extentEW",
        "E+W+S" => "https://w3id.org/panformal/ns/profile#extentEWS",
        "E+W+S+N.I." => "https://w3id.org/panformal/ns/profile#extentEWSNI",
        _ => unreachable!("unknown vocabulary term {name}"),
    }
}
pub const RDF: &str = "http://www.w3.org/1999/02/22-rdf-syntax-ns#";
pub const RDFS: &str = "http://www.w3.org/2000/01/rdf-schema#";
pub const DCTERMS: &str = "http://purl.org/dc/terms/";
pub const ELI: &str = "http://data.europa.eu/eli/ontology#";
pub const TIME: &str = "http://www.w3.org/2006/time#";
pub const LRML_VOCAB: &str = "http://docs.oasis-open.org/legalruleml/ns/v1.0/vocab#";
pub const RDF_TYPE: &str = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type";
pub const LABEL: &str = "http://www.w3.org/2000/01/rdf-schema#label";
pub const SUB_CLASS_OF: &str = "http://www.w3.org/2000/01/rdf-schema#subClassOf";
pub const IS_DEFINED_BY: &str = "http://www.w3.org/2000/01/rdf-schema#isDefinedBy";
pub const CONFORMS_TO: &str = "http://purl.org/dc/terms/conformsTo";
pub const TITLE: &str = "http://purl.org/dc/terms/title";
pub const LANGUAGE: &str = "http://purl.org/dc/terms/language";
pub const VERSION_DATE: &str = "http://data.europa.eu/eli/ontology#version_date";
pub const HAS_DURATION: &str = "http://www.w3.org/2006/time#hasDuration";
pub const DURATION: &str = "http://www.w3.org/2006/time#Duration";
pub const NUMERIC_DURATION: &str = "http://www.w3.org/2006/time#numericDuration";
pub const UNIT_TYPE: &str = "http://www.w3.org/2006/time#unitType";
pub const HAS_BEGINNING: &str = "http://www.w3.org/2006/time#hasBeginning";
pub const BEGINNINGS: &str = "https://w3id.org/panformal/ns/profile#beginnings";
pub fn beginning_ops(name: &str) -> &'static str {
    match name {
        "latest" => "https://w3id.org/panformal/ns/profile#latest",
        "earliest" => "https://w3id.org/panformal/ns/profile#earliest",
        _ => unreachable!("unknown vocabulary term {name}"),
    }
}
pub const IN_XSD_DATE: &str = "http://www.w3.org/2006/time#inXSDDate";
pub fn units(name: &str) -> &'static str {
    match name {
        "hour" => "http://www.w3.org/2006/time#unitHour",
        "day" => "http://www.w3.org/2006/time#unitDay",
        "working_day" => "https://w3id.org/panformal/ns/profile#unitWorkingDay",
        "week" => "http://www.w3.org/2006/time#unitWeek",
        "month" => "http://www.w3.org/2006/time#unitMonth",
        "year" => "http://www.w3.org/2006/time#unitYear",
        _ => unreachable!("unknown vocabulary term {name}"),
    }
}
pub fn conventions(name: &str) -> &'static str {
    match name {
        "eu-1182-71" => "http://data.europa.eu/eli/reg/1971/1182/oj",
        "uk-interpretation-act-1978" => "http://www.legislation.gov.uk/id/ukpga/1978/30",
        _ => unreachable!("unknown vocabulary term {name}"),
    }
}
pub const APPLICABLE: &str = "http://docs.oasis-open.org/legalruleml/ns/v1.0/vocab#Applicable";
pub const STARTS: &str = "http://docs.oasis-open.org/legalruleml/ns/v1.0/vocab#Starts";
pub const ENDS: &str = "http://docs.oasis-open.org/legalruleml/ns/v1.0/vocab#Ends";
pub const TEXT_QUOTE_SELECTOR: &str = "TextQuoteSelector";
