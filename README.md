# 지역별 고령화·의료 인프라 분석 AI Agent

전국 시·군·구의 고령화 수준과 의료기관·병상 분포를 비교하는 공공데이터 분석 프로젝트입니다.

## 분석 범위
- 지역: 전국 시·군·구
- 기간: 2016~2025년(통계별 실제 공표 범위와 확정 여부를 확인한 뒤 사용)
- 핵심 지표: 65세 이상 인구 및 비율, 의료기관 수, 전체 병상 수, 인구 대비 병상 수

## 현재 개발 단계
현재 저장소는 비어 있어 안전한 초기 프로젝트 구조부터 구성합니다. **통계표 ID와 분류/항목 코드는 실제 API 메타데이터 조회 전까지 확정값으로 간주하지 않습니다.** 기존 대화에서 언급된 후보 ID도 검증 전에는 수집에 사용하지 않습니다.

## 데이터 출처
- KOSIS OpenAPI: https://kosis.kr/openapi/
- KOSIS 통계자료 API 가이드: https://kosis.kr/openapi/devGuide/devGuide_0201List.do
- KOSIS 통계검색 API 가이드: https://kosis.kr/openapi/devGuide/devGuide_0701List.do
- HIRA 보건의료빅데이터개방시스템: https://opendata.hira.or.kr/

## 1. 로컬 실행
Python 3.11 이상을 권장합니다.

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

환경변수 `KOSIS_API_KEY`에 인증키를 설정한 뒤 통계표 후보를 검색합니다.

```powershell
$env:KOSIS_API_KEY="발급받은_인증키"
python -m src.discover_tables --query "병상 수"
python -m src.discover_tables --query "요양기관 수"
python -m src.discover_tables --query "주민등록인구"
```

인증키를 명령 기록, 코드, README, 이슈, 커밋 또는 로그에 남기지 마세요.

## 2. GitHub Actions Secret
저장소의 Settings → Secrets and variables → Actions → New repository secret에서 다음 이름으로 등록합니다.

- Name: `KOSIS_API_KEY`
- Secret: KOSIS에서 발급받은 인증키

이 저장소의 공개 코드에는 인증키가 포함되지 않습니다.

## 3. 데이터 수집 원칙
1. KOSIS 통계검색 API로 통계표 후보를 검색합니다.
2. 각 통계표의 기관 ID, 통계표 ID, 분류 코드(objL1~objL8), 항목 코드(itmId), 수록주기(prdSe)를 개발가이드와 실제 응답으로 확인합니다.
3. 2016~2025년의 제공 여부와 지역 단위를 확인합니다.
4. 동일한 행정구역 코드와 기준시점으로 자료를 결합합니다.
5. 결측값을 0으로 대체하지 않고 결측 사유를 기록합니다.
6. 원자료, 정제자료, 파생지표를 구분해 저장합니다.

## 4. 지표 정의
- 고령인구 비율(%) = 65세 이상 인구 ÷ 전체 인구 × 100
- 고령인구 1만 명당 의료기관 수 = 의료기관 수 ÷ 65세 이상 인구 × 10,000
- 고령인구 1만 명당 병상 수 = 전체 병상 수 ÷ 65세 이상 인구 × 10,000
- 인구 1,000명당 병상 수 = 전체 병상 수 ÷ 전체 인구 × 1,000

분모가 0이거나 누락된 경우 지표는 계산하지 않습니다.

## 5. 데이터 및 보안
- `.env`, 인증키, 개인 정보는 커밋하지 않습니다.
- 원자료의 재배포·저장 조건은 각 제공기관의 이용약관을 확인합니다.
- 행정구역 개편, 의료기관 분류 변경, 기준일 차이를 기록합니다.
- 이 프로젝트는 지역 수준의 통계 분석이며 개인별 의료 필요도나 의료 접근성을 직접 진단하지 않습니다.

## 프로젝트 구조
```
config/             통계표 설정(검증 후 입력)
data/raw/           원자료(기본적으로 Git 추적 제외)
data/processed/     정제 자료(기본적으로 Git 추적 제외)
src/                수집 및 분석 코드
.github/workflows/  자동화
```
