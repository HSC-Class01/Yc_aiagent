"""Small, secret-safe client for KOSIS OpenAPI."""
from __future__ import annotations

import json
import os
import re
from typing import Any

import requests
import json5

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

    def _get_json(self, path: str, params: dict[str, Any], method: str = "getList") -> Any:
        query = {"method": method, "apiKey": self.api_key, "format": "json", **params}
        response = self.session.get(f"{BASE}/{path}", params=query, timeout=self.timeout)
        response.raise_for_status()
        raw = response.text.lstrip("\ufeff \t\r\n")
        try:
            payload = response.json()
        except ValueError:
            # Some KOSIS endpoints return JavaScript-object-style data:
            # [{ORG_ID:"117",ORG_NM:"..."}], which is not strict JSON.
            # Quote bare property names, then parse; never evaluate the response.
            normalized = re.sub(
                r'([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:',
                r'\1"\2":',
                raw,
            )
            try:
                payload = json.loads(normalized)
            except ValueError:
                try:
                    # KOSIS search sometimes emits JSON5-like text with unquoted keys.
                    payload = json5.loads(raw)
                except ValueError as exc:
                    excerpt = raw[:500].replace(self.api_key, "[REDACTED]")
                excerpt = re.sub(r"(?i)(apiKey[=: ]+)[^&\s<]+", r"\1[REDACTED]", excerpt)
                content_type = response.headers.get("Content-Type", "unknown")
                    raise KosisError(
                        f"KOSIS 응답을 JSON으로 해석할 수 없습니다 "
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

    def get_table_meta(self, *, org_id: str, table_id: str, meta_type: str,
                       obj_id: str | None = None) -> Any:
        """Fetch KOSIS table metadata (TBL, PRD, ITM)."""
        if meta_type not in {"TBL", "PRD", "ITM"}:
            raise ValueError("meta_type은 TBL, PRD, ITM 중 하나여야 합니다.")
        params: dict[str, Any] = {"type": meta_type, "orgId": org_id, "tblId": table_id}
        if obj_id:
            params["objId"] = obj_id
        return self._get_json("statisticsData.do", params, method="getMeta")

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
