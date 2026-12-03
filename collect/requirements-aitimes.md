# AI타임스 뉴스 목록 수집

## 1. 요구사항

- AI타임스 전체 기사 목록을 10쪽까지 수집한다.
- 기사 제목, 날짜, 기자, 링크를 수집한다.
- 수집한 데이터를 CSV 파일로 저장한다.

## 2. 요구사항 체크리스트

- [ ] 기사 목록 10쪽을 수집한다.
- [ ] 동일한 기사 링크가 중복되지 않는다.
- [ ] 기사 본문과 요약은 수집하지 않는다.
- [ ] 날짜는 YYYY-MM-DD HH:MM 형식으로 저장한다.
- [ ] 엑셀에서 한글이 깨지지 않는다.
- [ ] 요청 사이에 1초씩 대기한다.
- [ ] 중단 후 다시 실행하면 이미 수집한 페이지를 건너뛴다.
- [ ] 수집 결과와 전체 기사 수를 터미널에 출력한다.

## 3. 기술 조건

- 수집 대상: https://www.aitimes.com/news/articleList.html?view_type=sm
- 실제 요청 경로: /news/ajaxArticlePaging.php
- HTTP 메서드: GET
- 응답 형식: JSON
- 페이지당 기사 수: 20개
- 구현 파일: collect/aitimes.py
- 저장 파일: collect/news_aitimes.csv
- 파이썬 표준 라이브러리만 사용한다.
- 기존 pyproject.toml을 변경하지 않는다.
- CSV 파일을 외부에 업로드하지 않는다.
- 프로그램 실행은 사용자가 직접 한다.
- 실행 명령어: uv run python collect/aitimes.py