"""Remove service credentials from saved runs and API responses."""
from copy import deepcopy
from urllib.parse import urlsplit


def public_config(config: dict) -> dict:
    result = deepcopy(config)
    ingestion = result.get("news", {}).get("ingestion", {})
    ingestion.pop("alpha_vantage_api_key", None)
    for name in ("redis", "rabbitmq"):
        bus = result.get("event_bus", {}).get(name, {})
        if bus.get("url"):
            url = urlsplit(bus["url"])
            bus["url"] = url._replace(netloc=url.netloc.rsplit("@", 1)[-1], query="", fragment="").geturl()
    return result
