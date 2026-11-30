"""Small, secret-safe client for KOSIS OpenAPI."""
from __future__ import annotations

import os
import re
from typing import Any

import requests

BASE = "https://kosis.kr/openapi"


class KosisError(RuntimeError):
    pass


class KosisClient:
    def __init__(self, api_key: str | None = None, timeout: int = 30):
        self.api_key = api_key or os.getenv("KOSIS_API_KEY")
        if not self.api_key:
            raise KosisError("KOSIS_API_KEY 환경변수가 설정되지 않았습니다.")
        self.timeout = timeout
        self.session = requests.Session()

    def _get_json(self, path: str, params: dict[str, Any]) -> Any:
        query = {"method": "getList", "apiKey": self.api_key, "format": "json", **params}
        response = self.session.get(f"{BASE}/{path}", params=query, timeout=self.timeout)
        response.raise_for_status()
        try:
            return response.json()
        except ValueError as exc:
            # Show a small, sanitized response excerpt to diagnose HTML/XML/API errors.
            # Never print the request URL or the API key.
            excerpt = response.text[:500]
            excerpt = excerpt.replace(self.api_key, "[REDACTED]")
            excerpt = re.sub(r"(?i)(apiKey[=: ]+)[^&\s<]+", r"\1[REDACTED]", excerpt)
            content_type = response.headers.get("Content-Type", "unknown")
            raise KosisError(
                f"KOSIS 응답이 JSON이 아닙니다 "
                f"(HTTP {response.status_code}, Content-Type: {content_type}). "
                f"응답 일부(민감정보 제거): {excerpt!r}"
            ) from exc
        if isinstance(payload, dict) and (payload.get("err") or payload.get("errMsg")):
            raise KosisError(f"KOSIS API 오류: {payload.get('errMsg', payload.get('err'))}")
        return payload

    def search_tables(self, query: str, count: int = 100) -> Any:
        """Search KOSIS statistical tables by name."""
        return self._get_json(
            "statisticsSearch.do",
            {"searchNm": query, "sort": "RANK", "startCount": "1",
             "resultCount": str(count)},
        )

    def get_table_data(self, *, org_id: str, table_id: str, item_id: str,
                       obj_l1: str, period: str, start: str, end: str,
                       frequency: str = "Y", **classifications: str) -> Any:
        """Fetch selected table data after metadata codes have been verified."""
        params: dict[str, Any] = {
            "orgId": org_id, "tblId": table_id, "itmId": item_id,
            "objL1": obj_l1, "prdSe": frequency,
            "startPrdDe": start, "endPrdDe": end,
            "jsonVD": "Y",
        }
        for key, value in classifications.items():
            if key not in {f"objL{i}" for i in range(2, 9)}:
                raise ValueError(f"허용되지 않는 분류 파라미터: {key}")
            params[key] = value
        return self._get_json("Param/statisticsParameterData.do", params)
