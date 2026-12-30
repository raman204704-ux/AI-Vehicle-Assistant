import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

MANUFACTURER_DOMAINS: dict[str, tuple[str, ...]] = {
    "tata": ("tatamotors.com",),
    "tatamotors": ("tatamotors.com",),
    "royalenfield": ("royalenfield.com",),
    "mahindra": ("mahindra.com",),
    "maruti": ("marutisuzuki.com",),
    "marutisuzuki": ("marutisuzuki.com",),
    "hyundai": ("hyundai.com",),
    "toyota": ("toyotabharat.com", "toyota.com"),
    "honda": ("hondacarindia.com", "honda.com"),
    "kia": ("kia.com",),
}
REPUTABLE_AUTOMOTIVE_DOMAINS = {
    "ackodrive.com",
    "autocarindia.com",
    "carandbike.com",
    "cardekho.com",
    "carwale.com",
    "spinny.com",
    "zigwheels.com",
}
AUTOMOTIVE_HOST_TERMS = {
    "auto",
    "automotive",
    "bike",
    "car",
    "cars",
    "motor",
    "motors",
    "vehicle",
    "vehicles",
}
GOVERNMENT_DOMAINS = {
    "gov",
    "gov.au",
    "gov.in",
    "gov.uk",
    "nic.in",
}
DOCUMENTATION_TERMS = {
    "manual",
    "maintenance",
    "schedule",
    "service",
    "interval",
    "owner",
}
EXCLUDED_NON_AUTO_SUBDOMAINS = (
    "powerequipment.",
    "powersports.",
    "marine.",
    "generators.",
    "lawnmowers.",
    "snowblowers.",
    "outboard.",
    "atv.",
    "stage.",
    "staging.",
)
YEAR_PATTERN = re.compile(r"\b(19[6-9]\d|20[0-3]\d)\b")
HONDA_OM_CODE_PATTERN = re.compile(
    r"/pubs/om/[a-z]{2}(\d{2})(\d{2})",
    re.IGNORECASE,
)
HYBRID_OR_EV_TERMS = ("ehev", "e-hev", "e:hev", "hybrid", "electric", "phev")


def is_public_source_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if (
            parsed.scheme not in {"http", "https"}
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or host.casefold() == "localhost"
            or host.casefold().endswith(
                (
                    ".localhost",
                    ".local",
                    ".internal",
                    ".test",
                    ".example",
                    ".invalid",
                    ".onion",
                )
            )
        ):
            return False
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return "." in host
        return address.is_global
    except ValueError:
        return False


def is_excluded_non_auto_host(host: str) -> bool:
    normalized = host.casefold().rstrip(".")
    return any(
        normalized.startswith(prefix) or f".{prefix}" in normalized
        for prefix in EXCLUDED_NON_AUTO_SUBDOMAINS
    )


def is_mismatched_era_document(
    title: str,
    url: str,
    vehicle: dict[str, Any] | None,
) -> bool:
    if not vehicle:
        return False
    target_year = vehicle.get("year")
    if not isinstance(target_year, int):
        return False
    header_text = f"{title} {url}".casefold()
    if str(target_year) in header_text:
        return False
    header_years = [int(y) for y in YEAR_PATTERN.findall(header_text)]
    if header_years and all(abs(y - target_year) >= 6 for y in header_years):
        return True
    om_match = HONDA_OM_CODE_PATTERN.search(url)
    if om_match:
        yy = int(om_match.group(1))
        inferred_year = 1900 + yy if yy >= 70 else 2000 + yy
        if abs(inferred_year - target_year) >= 6:
            return True
    return False


def vehicle_match_score(
    title: str,
    url: str,
    content: str,
    vehicle: dict[str, Any] | None,
) -> float:
    if not vehicle:
        return 0.0
    header_text = f"{title} {url}".casefold()
    sample_text = f"{header_text} {content[:2000]}".casefold()
    score = 0.0
    model_slug = (vehicle.get("model") or "").strip().casefold()
    if model_slug and model_slug in header_text:
        score += 3.0
    elif model_slug and model_slug in sample_text:
        score += 1.5

    market = (vehicle.get("market") or "").strip().casefold()
    if market and market in sample_text:
        score += 0.75

    fuel_type = (vehicle.get("fuel_type") or "").strip().casefold()
    if fuel_type in {"petrol", "gasoline", "diesel"}:
        if any(term in header_text for term in HYBRID_OR_EV_TERMS):
            score -= 1.5

    target_year = vehicle.get("year")
    if isinstance(target_year, int):
        target_str = str(target_year)
        if target_str in header_text:
            score += 2.5
        elif target_str in sample_text:
            score += 1.0
        else:
            header_years = [int(y) for y in YEAR_PATTERN.findall(header_text)]
            if header_years and all(abs(y - target_year) >= 4 for y in header_years):
                score -= 3.0
            om_match = HONDA_OM_CODE_PATTERN.search(url)
            if om_match:
                yy = int(om_match.group(1))
                inferred_year = 1900 + yy if yy >= 70 else 2000 + yy
                if abs(inferred_year - target_year) >= 4:
                    score -= 3.0
    return score


def host_matches_domain(host: str, domains: tuple[str, ...] | set[str]) -> bool:
    return any(host == domain or host.endswith(f".{domain}") for domain in domains)


def official_manufacturer_domains(manufacturer: str) -> tuple[str, ...]:
    manufacturer_slug = "".join(re.findall(r"[a-z0-9]+", manufacturer.casefold()))
    return next(
        (
            domains
            for alias, domains in MANUFACTURER_DOMAINS.items()
            if manufacturer_slug == alias or manufacturer_slug.startswith(alias)
        ),
        (),
    )


def source_quality(
    host: str,
    manufacturer: str,
    title: str = "",
    url: str = "",
) -> tuple[int, str]:
    normalized_host = host.casefold().rstrip(".")
    if is_excluded_non_auto_host(normalized_host):
        return 0, "unrelated_product_line"
    documentation_text = f"{title} {url}".casefold()
    domains = official_manufacturer_domains(manufacturer)
    if host_matches_domain(normalized_host, domains):
        if any(term in documentation_text for term in DOCUMENTATION_TERMS):
            return 5, "manufacturer_documentation"
        return 4, "manufacturer"
    if host_matches_domain(normalized_host, GOVERNMENT_DOMAINS):
        return 4, "government"
    if host_matches_domain(normalized_host, REPUTABLE_AUTOMOTIVE_DOMAINS):
        return 3, "reputable_automotive_publication"
    if any(term in normalized_host.split(".") for term in AUTOMOTIVE_HOST_TERMS):
        return 2, "general_automotive_website"
    return 1, "unverified_web"


def build_search_query(
    question: str,
    vehicle: dict[str, Any],
) -> str:
    details = [
        vehicle["manufacturer"],
        vehicle["model"],
        str(vehicle["year"]),
        vehicle["fuel_type"],
    ]
    if vehicle.get("engine"):
        details.append(vehicle["engine"])
    if vehicle.get("market"):
        details.append(vehicle["market"])
    details.extend([question, "maintenance schedule manufacturer documentation"])
    return " ".join(details)


def build_search_queries(
    question: str,
    vehicle: dict[str, Any],
) -> list[str]:
    broad_query = build_search_query(question, vehicle)
    manufacturer = vehicle["manufacturer"]
    domains = official_manufacturer_domains(manufacturer)
    official_terms = "owner manual maintenance schedule service intervals"
    targeted_queries = [
        f"site:{domain} {broad_query} {official_terms}"
        for domain in domains
    ]
    if not targeted_queries:
        targeted_queries.append(
            f"{broad_query} official {manufacturer} {official_terms}"
        )
    return list(dict.fromkeys([*targeted_queries, broad_query]))
