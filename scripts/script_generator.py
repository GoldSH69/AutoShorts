#!/usr/bin/env python3
"""
Gemini API 스크립트 생성 - v6.3 (SNS 캡션 해시태그 완전 제거 강화)
변경: 캡션 본문 내 모든 #해시태그 패턴 제거 (줄 끝/본문 중간 모두 대응)
"""

import time
import re
import json
from pathlib import Path
from utils import (
    logger, get_project_root, get_env, safe_json_loads,
    read_file, read_json, write_json, get_today_str, get_weekday, generate_hash
)
from topic_inventory import get_topic_inventory

try:
    from google import genai
    from google.genai import types
except ImportError:
    logger.error("google-genai 패키지를 설치하세요 (pip install google-genai)")
    raise

try:
    # U20 A-6: 검수 스크립트와 동일한 불용어 집합 사용
    from topic_audit import STOPWORDS as DEDUP_STOPWORDS
except ImportError:
    DEDUP_STOPWORDS = frozenset({
        "이유", "방법", "사람", "진짜", "심리", "것", "수", "오늘", "당신",
    })


# ─── 상수 ───
# ─── 블로그 홍보 문구 ───
BLOG_CTA_NARRATION = "당신의 경험을 댓글로 공유 해주세요!"
BLOG_URL = "https://mindground.org"
BLOG_FOOTER_INSTAGRAM = "🧠 더 많은 심리학 콘텐츠 → 프로필 링크 확인!"
BLOG_FOOTER_TIKTOK = "🧠 더 많은 심리학 콘텐츠 → 프로필 링크!"
# ─── 스크립트 글자수 기준 ───
SCRIPT_MIN_CHARS = 260
SCRIPT_MAX_CHARS = 320
# 제목: 한글 본문 30자 + 영어 검색용 괄호 1개, 전체 45자 이내
TITLE_BODY_MAX_CHARS = 30
TITLE_MAX_CHARS = 45

# ─── 중간 재후킹 문구 로테이션 (고정 표현 반복 방지) ───
# 기존에는 프롬프트가 "하지만 진짜 ~은 따로 있습니다"를 고정 예시로 강제해
# 거의 모든 영상에 같은 문구가 나왔다. 요일+주제번호로 결정적으로 돌려쓴다.
REHOOK_VARIANTS = (
    "하지만 여기서 반전이 하나 있습니다.",
    "그런데 정작 중요한 건 다른 데 있습니다.",
    "문제는 그다음 순간에 터집니다.",
    "이때 대부분이 놓치는 지점이 있습니다.",
    "잠깐, 여기서 방향이 완전히 달라집니다.",
    "진짜 이유는 조금 더 안쪽에 숨어 있습니다.",
    "그런데 이 공식이 깨지는 순간이 있습니다.",
    "여기서 한 가지가 더 걸립니다.",
)

# 반복 사용 금지 문구 (모델이 습관적으로 되돌아가는 표현)
OVERUSED_REHOOK_PATTERNS = ("따로 있습니다", "따로 있")

# ─── 카테고리별 소재 목록 삭제됨 (config/topics.json 참조) ───

# thinking 모델 판별 (2.5 계열: thinking_budget)
THINKING_MODELS = {
    'gemini-2.5-flash',
    'gemini-2.5-pro',
}

# Gemini 4 시리즈: thinking_level(low/medium/high/xhigh) 사용
GEMINI4_PREFIX = 'gemini-4'

# 인스타/틱톡에서 제거할 플랫폼/채널 전용 태그 (소문자 비교)
PLATFORM_TAGS_TO_REMOVE = {
    "#shorts", "#short", "#youtubeshorts", "#youtube",
    "#reels", "#reel", "#instagramreels",
    "#tiktok", "#fyp", "#foryou", "#foryoupage",
    "#쇼츠", "#유튜브쇼츠", "#유튜브", "#릴스", "#틱톡",
    "#뇌를깨우는30초",
}

# 틱톡에서는 허용할 태그
TIKTOK_ALLOWED_TAGS = {"#foryou", "#foryoupage"}

INSTAGRAM_HASHTAG_LIMIT = 5
TIKTOK_HASHTAG_LIMIT = 5

# 해시태그 최소 보장용 기본 풀
DEFAULT_HASHTAGS_KO = [
    "#심리학", "#자기계발", "#뇌과학", "#마인드셋", "#멘탈",
    "#psychology", "#mindset", "#selfimprovement",
]

TIKTOK_DEFAULT_HASHTAGS = [
    "#심리학", "#자기계발", "#뇌과학", "#psychology", "#mindset",
]

# ─── 제목 맨 뒤 범용 영어 괄호 제거용 (U37: 관련 용어만 허용 후처리) ───
# 프롬프트 규칙을 모델이 어겨 "(Psychology)" 같은 범용어를 붙여도
# 리젝(재생성/API 재호출) 없이 괄호만 벗겨낸다. 관련 용어는 유지.
GENERIC_TITLE_EN_PAREN = frozenset({
    "psychology", "lovepsychology", "darkpsychology",
    "self", "selfimprovement", "selfdevelopment",
    "love", "brain", "mind", "mindset",
    "psy", "psycho", "psych", "brainhack",
    "shorts", "short", "healing", "life", "heart",
})


def is_thinking_model(model_name):
    """thinking 모델인지 확인 (lite는 제외)"""
    name = model_name.lower().replace('models/', '')
    if 'lite' in name:
        return False
    for tm in THINKING_MODELS:
        if tm in name:
            return True
    return False


def is_gemini4_model(model_name):
    """Gemini 4 시리즈 여부 (thinking_level 사용)"""
    return model_name.lower().replace('models/', '').startswith(GEMINI4_PREFIX)


class ScriptGenerator:
    """Gemini 스크립트 생성기 v6.3 - SNS 캡션 해시태그 완전 제거"""
    
    def __init__(self, config):
        self.config = config
        self.api_key = get_env('GEMINI_API_KEY', required=True)
        
        self.model_name = config.get_gemini_model()
        self.fallback_models = config.get_gemini_fallback_models()
        self.max_tokens = config.get_gemini_max_tokens()
        self.retry_count = config.get_gemini_retry_count()
        self.request_timeout = config.get_gemini_request_timeout()
        self.thinking_budget = config.get('gemini', 'thinking_budget', default=2048)
        self.thinking_level = config.get('gemini', 'thinking_level', default='low')
        self.max_total_seconds = config.get('gemini', 'max_total_seconds', default=900)
        self.min_model_interval = config.get('gemini', 'min_model_interval', default=15)
        self.max_calls_per_job = config.get('gemini', 'max_calls_per_job', default=8)
        self._last_model_call_at = {}
        self._job_call_count = 0
        self._job_budget_exhausted = False

        # google-genai Client 생성 (HttpOptions.timeout 단위: ms)
        timeout_ms = int(self.request_timeout * 1000)
        try:
            self.client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=timeout_ms),
            )
        except TypeError:
            logger.warning("  http_options 미지원 SDK, 타임아웃 없이 생성")
            self.client = genai.Client(api_key=self.api_key)

        # 마지막 호출 실패 성격 (True=재시도 무의미: 401/403/404/429)
        self.last_error_hard = False
        self.last_error_reason = ''
        
        self.project_root = get_project_root()
        
        # topics.json 로드
        self.topics_file = self.project_root / "config" / "topics.json"
        self.topics_data = read_json(self.topics_file)
        if not self.topics_data:
            logger.warning("topics.json 파일이 없거나 비어 있습니다.")
            self.topics_data = {}
            
        logger.info(f"ScriptGenerator v6.3 초기화 (요일별 순차 처리 적용)")
        logger.info(f"  주력 모델: {self.model_name} ({self._model_mode_label(self.model_name)})")
        logger.info(f"  백업 모델: {self.fallback_models}")
        logger.info(f"  max_output_tokens: {self.max_tokens}")
        logger.info(f"  thinking_level: {self.thinking_level} / 전체 시도 예산: {self.max_total_seconds}초")
        logger.info(f"  인스타 해시태그 제한: {INSTAGRAM_HASHTAG_LIMIT}개")
        logger.info(f"  틱톡 해시태그 제한: {TIKTOK_HASHTAG_LIMIT}개")

    @staticmethod
    def _model_mode_label(model_name):
        """모델 세대별 thinking 설정 방식"""
        if is_gemini4_model(model_name):
            return 'thinking_level'
        if is_thinking_model(model_name):
            return 'thinking_budget'
        return '기본'

    def _budget_exceeded(self, started_at):
        """전체 모델 시도 예산(초) 초과 여부"""
        return (time.monotonic() - started_at) > self.max_total_seconds

    def _mark_hard_fail(self, reason):
        """재시도해도 결과가 바뀌지 않는 실패 표시"""
        self.last_error_hard = True
        self.last_error_reason = reason

    def _reset_job_budget(self):
        """작업 시작 시 호출 예산·RPM 추적 상태 초기화"""
        self._last_model_call_at = {}
        self._job_call_count = 0
        self._job_budget_exhausted = False

    def _prepare_api_call(self, model_name):
        """RPM 보호(동일 모델 최소 간격) + RPD 보호(작업당 호출 예산)"""
        if self._job_budget_exhausted or self._job_call_count >= self.max_calls_per_job:
            self._job_budget_exhausted = True
            self._mark_hard_fail(f'작업 호출 예산 초과({self.max_calls_per_job}회)')
            logger.error(f"  ⛔ 작업 호출 예산 초과 ({self._job_call_count}/{self.max_calls_per_job}) → API 호출 생략")
            return False

        last = self._last_model_call_at.get(model_name)
        if last is not None:
            wait_sec = self.min_model_interval - (time.monotonic() - last)
            if wait_sec > 0:
                logger.info(f"  ⏳ RPM 보호: {model_name} 재호출까지 {wait_sec:.1f}초 대기")
                time.sleep(wait_sec)

        self._job_call_count += 1
        self._last_model_call_at[model_name] = time.monotonic()
        return True
    
    # ─── 프롬프트 ───
    
    def _load_prompt_template(self, category_id, language='ko'):
        """프롬프트 로드"""
        prompts_dir = self.project_root / "config" / "prompts"
        prompt_file = prompts_dir / f"{category_id}.txt"
        
        if prompt_file.exists():
            template = read_file(prompt_file)
            logger.info(f"프롬프트 로드: {prompt_file.name}")
            return template
        
        logger.warning(f"프롬프트 파일 없음, 기본 프롬프트 사용")
        return self._get_default_prompt(category_id, language)
    
    def _get_default_prompt(self, category_id, language='ko'):
        """기본 프롬프트 (v6.3 - 캡션 본문 해시태그 금지 강화)"""
        category_name = self.config.get_category_name(language=language)
        
        return f"""유튜브 쇼츠 "뇌를 깨우는 30초" 채널의 "{category_name}" 스크립트를 작성하세요.

규칙:
- 한국어 나레이션 150-250자
- 첫 문장: 강력한 후킹 (질문 또는 충격적 사실)
- 중간: 반전/놀라운 사실
- 마지막: 구독 유도 1문장
- 실제 심리학 근거 기반

이전 주제: {{previous_topics}}

배경 영상 키워드 규칙:
search_keywords는 Pexels에서 검색할 영어 키워드 4개를 배열로 생성하세요:
- 각 키워드는 1~3단어의 영어 (예: "brain neuron", "thinking person", "romantic heterosexual couple", "morning sunlight")
- 영상 내용의 4단계 흐름(후킹, 공감, 원리, 해결)과 맞는 키워드
- 인물 등장 시 매력적인 남녀 커플 (attractive heterosexual couple, man and woman) 키워드 선호
- ⚠️ 절대 금지: 동성 커플/키스 장면 (same sex, gay, men kissing 등 금지), 과도한 스킨십, 임산부/만삭(pregnant, pregnancy, maternity 등 금지)
- 4개가 서로 다른 느낌이어야 함 (다양한 배경 전환을 위해)

SNS 캡션 규칙:

⚠️ 중요: instagram_caption과 tiktok_caption 본문에는 #해시태그를 절대 넣지 마세요!
해시태그는 반드시 instagram_hashtags, tiktok_hashtags 필드에만 넣으세요.

인스타그램:
- instagram_caption: 3~5줄 본문 (이모지 포함, 마지막에 팔로우 유도 CTA)
  ⚠️ 본문에 #해시태그 넣지 말 것!
- instagram_hashtags: 콘텐츠 핵심 해시태그 정확히 5개만 배열로 생성
  - 콘텐츠 주제와 직접 관련된 구체적 키워드만 사용
  - 한국어+영어 혼합 가능 (예: "#심리학", "#뇌과학", "#psychology")
  - 아래 태그는 절대 넣지 말 것:
    → #shorts #reels #유튜브 #쇼츠 #릴스 #뇌를깨우는30초 (플랫폼/채널명 태그)
  - 너무 포괄적인 태그 금지 (예: #일상 #공부 #정보)

틱톡:
- tiktok_caption: 1~2줄 짧은 후킹 (이모지 포함)
  ⚠️ 본문에 #해시태그 넣지 말 것!
- tiktok_hashtags: 해시태그 5~7개 배열로 생성
  - #fyp는 틱톡 전용이므로 포함 가능
  - 아래 태그는 절대 넣지 말 것:
    → #shorts #유튜브 #쇼츠 #뇌를깨우는30초 (타 플랫폼/채널명 태그)

반드시 아래 JSON 형식으로만 출력하세요. 해시태그는 반드시 배열(리스트)로 출력하세요.

{{
  "title": "영상 제목 (한글 본문 15~30자 + 영어 검색용 괄호 1개, 전체 45자 이내. 앞 15자 안에 핵심 한글 검색어 1개 필수. 이모지·채널명·일본어 금지. 영어는 본문 근거용어와 일치하는 관련 심리학/뇌과학 용어일 때만 맨 뒤 (괄호) 1개 유지 — 영어 검색 유입용. (Psychology)(Self)(Love)(Brain) 같은 범용어·카테고리명 금지)",
  "hook": "첫 2초 후킹 문장 (15자 이내, 인사·배경 설명 금지, 인물/행동/인용으로 즉시 시작)",
  "body": "본문 내용",
  "cta": "마무리 CTA",
  "comment_cta": "고정댓글용 2지선다 질문 1문장 (예: '당신은 참는 쪽? 바로 말하는 쪽?', full_script에 덧붙이지 말 것)",
  "full_script": "전체 나레이션 (hook+body+cta를 자연스럽게 연결)",
  "description": "유튜브 설명 50자 이내",
  "search_keywords": ["영어키워드1", "영어키워드2", "영어키워드3"],
  "instagram_caption": "인스타그램 본문 3~5줄 (해시태그 넣지 말 것)",
  "instagram_hashtags": ["#주제태그1", "#주제태그2", "#주제태그3", "#영어태그1", "#영어태그2"],
  "tiktok_caption": "틱톡 후킹 1~2줄 (해시태그 넣지 말 것)",
  "tiktok_hashtags": ["#주제태그1", "#주제태그2", "#주제태그3", "#영어태그1"]
}}"""
    
    # ─── 히스토리 ───
    
    def _load_history(self):
        history_config = self.config.get_history_config()
        history_file = self.project_root / history_config.get('file', 'history/generated_topics.json')
        return read_json(history_file)
    
    def _save_history(self, category_id, topic_data):
        history_config = self.config.get_history_config()
        if not history_config.get('enabled', True):
            return
        
        history_file = self.project_root / history_config.get('file', 'history/generated_topics.json')
        max_records = history_config.get('max_records', 500)
        
        history = read_json(history_file)
        if 'topics' not in history:
            history['topics'] = []
        
        history['topics'].append({
            'date': get_today_str(),
            'category': category_id,
            'title': topic_data.get('title', ''),
            'hash': generate_hash(topic_data.get('full_script', '')),
            'no': topic_data.get('no', 1),
        })
        
        if len(history['topics']) > max_records:
            history['topics'] = history['topics'][-max_records:]
        
        history['last_updated'] = get_today_str()
        write_json(history_file, history)
        logger.info(f"히스토리 저장 (총 {len(history['topics'])}개, 번호: {topic_data.get('no', 1)})")

    def update_history_video_id(self, category_id, no, video_id):
        """E-1(U9): 업로드 성공 후 히스토리에 video_id를 보충 기록한다.

        가산 필드라 순번 선택(_select_sequential_topic)·이전 주제 조회에 영향 없음.
        생성 직후(당일) 기록 중 video_id가 비어 있는 가장 최근 건에만 기입한다.
        """
        if not video_id:
            return False
        history_config = self.config.get_history_config()
        if not history_config.get('enabled', True):
            return False
        history_file = self.project_root / history_config.get('file', 'history/generated_topics.json')
        history = self._load_history()
        topics = history.get('topics', [])
        for record in reversed(topics):
            if (record.get('category') == category_id
                    and str(record.get('no')) == str(no)
                    and not record.get('video_id')):
                record['video_id'] = video_id
                history['last_updated'] = get_today_str()
                write_json(history_file, history)
                logger.info(f"히스토리 video_id 기록: [{category_id} no.{no}] {video_id}")
                return True
        logger.warning(f"히스토리 video_id 기록 대상 없음: [{category_id} no.{no}]")
        return False
    
    def _get_previous_topics(self, category_id):
        history = self._load_history()
        topics = history.get('topics', [])
        same_cat = [t for t in topics if t.get('category') == category_id]
        recent = same_cat[-50:]
        if not recent:
            return "아직 없음"
        return '\n'.join([f"- {t.get('title', '')}" for t in recent])

    def _select_sequential_topic(self, category_id):
        """
        요일별 순차 주제 선택
        - 히스토리 파일에서 해당 카테고리의 마지막 실행 번호(no)를 조회
        - next_no = last_no + 1
        - next_no가 카테고리의 주제 개수를 초과하면 1로 순환
        - 해당 번호의 주제와 썸네일 후킹 문구를 반환
        """
        category_topics = self.topics_data.get(category_id, [])
        if not category_topics:
            logger.warning(f"  카테고리 '{category_id}'의 순차 주제 목록이 없습니다.")
            return 1, "자유 주제", "자유 주제 후킹"

        # 실제 재고(전체/사용/남음)를 로그로 남긴다. 카테고리 총량은 하드코딩하지 않는다.
        try:
            total, used, remaining = get_topic_inventory(category_id)
            logger.info(f"  주제 재고: {remaining}/{total} 남음 (사용 {used})")
            if remaining <= 3:
                logger.warning(f"  ⚠️ 주제 재고 부족: [{category_id}] {remaining}개 남음")
        except Exception as e:
            logger.warning(f"  주제 재고 계산 실패: {e}")

        # 히스토리 로드 및 해당 카테고리 최신 이력 탐색
        history = self._load_history()
        previous = history.get('topics', [])
        same_cat = [t for t in previous if t.get('category') == category_id]
        
        # 마지막으로 진행된 번호 찾기 (뒤에서부터 탐색)
        last_no = 0
        for record in reversed(same_cat):
            if 'no' in record:
                try:
                    last_no = int(record['no'])
                    break
                except (ValueError, TypeError):
                    continue

        next_no = last_no + 1
        if next_no > len(category_topics):
            logger.info(f"  🔄 모든 주제({len(category_topics)}개)가 소진되어 1번으로 순환합니다.")
            next_no = 1

        topic_entry = category_topics[next_no - 1]
        selected_no = topic_entry.get('no', next_no)
        selected_topic = topic_entry.get('topic', '')
        selected_hook = topic_entry.get('thumbnail_hook', '')

        logger.info(f"  🎯 순차 주제 선택: [{category_id}] 번호 {selected_no}/{len(category_topics)}")
        logger.info(f"     주제: '{selected_topic}'")
        logger.info(f"     썸네일 후킹: '{selected_hook}'")

        return selected_no, selected_topic, selected_hook

    def _select_rehook(self, no=None, weekday=None):
        """중간 재후킹 문구를 요일+주제번호로 결정적으로 선택한다.

        같은 날짜/번호면 항상 같은 문구가 나오고, 연속 영상끼리는
        요일이 바뀌므로 다른 문구가 선택된다(8개 순환).
        """
        try:
            idx = (int(weekday) if weekday is not None else 0) + int(no or 0)
        except (TypeError, ValueError):
            idx = 0
        return REHOOK_VARIANTS[idx % len(REHOOK_VARIANTS)]

    def _format_instruction(self, no=None, weekday=None):
        """U23 C-2 수정: 요일 기반 포맷 지시문 (해결형/자기진단형/이분법형 순환).

        기존 no 기반은 카테고리별 번호가 동기화되면(예: dark19/love19/rel19)
        연속 며칠이 같은 포맷이 되어 "매번 3개 나열"로 보이는 구조적 결함이 있다.
        1일 1영상+요일별 카테고리 구조에 맞춰 weekday(0=월) 우선으로 순환한다:
        월/목/일=해결형, 화/금=자기진단형, 수/토=이분법형.
        weekday가 없으면 하위호환으로 no 기반 폴백.

        CTA 단일문장(U2)·2단 구조(U7) 규칙과 양립하도록 CTA는 1개 호흡으로 둔다.
        해결형/이분법형에는 N개 나열 금지 문구를 명시한다 (모델의 리스트 관성 차단).
        """
        slot = None
        if weekday is not None:
            try:
                slot = int(weekday) % 3
            except (TypeError, ValueError):
                slot = None
        if slot is None:
            try:
                slot = int(no) % 3
            except (TypeError, ValueError):
                slot = 0
        if slot == 1:
            return ("자기진단형: 본문에 정확히 3가지 체크 항목을 제시하고, 시청자가 해당 개수를 "
                    "세며 끝까지 보게 하세요. 4개 이상으로 늘리지 마세요. 마무리는 저장/공유 또는 "
                    "루프형 1문장을 우선하고, 댓글 유도는 선택입니다.")
        if slot == 2:
            return ("이분법 논쟁형: A형 vs B형 양자택일 구도로만 서술하세요. "
                    "첫째/둘째/셋째, 1.2.3., N가지식 3개 이상 나열은 절대 금지입니다. "
                    "3번째 유형·3번째 경우를 만들지 마세요. 마무리는 A/B 구도를 되받는 "
                    "루프형 또는 저장/공유 1문장을 우선하고, 댓글 유도는 선택입니다.")
        return ("해결형: 프롬프트의 4단계 구조대로 문제→원리→해결 서사로 작성하세요. "
                "첫째/둘째/셋째, 1.2.3., N가지식 3개 이상 나열은 절대 금지입니다. "
                "One-Action Rule(단 1가지 즉각 실천)만 제시하고, 2번째·3번째 팁을 추가하지 마세요.")

    def _format_slot(self, no=None, weekday=None):
        """로테이션 슬롯 번호만 반환 (검증용). _format_instruction과 동일 규칙."""
        if weekday is not None:
            try:
                return int(weekday) % 3
            except (TypeError, ValueError):
                pass
        try:
            return int(no) % 3
        except (TypeError, ValueError):
            return 0

    def _has_forbidden_listicle(self, text):
        """해결형/이분법 슬롯에서 금지된 열거형 나열이 있는지 검사.

        숫자 자체(24시간, 30% 등)는 허용하고, 열거 마커만 본다:
        첫째/둘째/셋째, 첫 번째/두 번째/세 번째 3종 완결, N가지(N>=2) 표현.
        """
        if not text:
            return False
        markers = re.findall(r'첫째|둘째|셋째', text)
        if len(markers) >= 2:
            return True
        ordered = re.findall(r'첫 번째|두 번째|세 번째', text)
        if len(ordered) >= 2:
            return True
        if re.search(r'[2-9]\s*가지', text):
            return True
        return False
        
    # ─── Gemini API 호출 ───

    def _call_gemini(self, prompt, model_name, use_json_mode=True):
        """Gemini API 호출 (google-genai SDK, 모델 세대별 파라미터 자동 조정)"""
        thinking = is_thinking_model(model_name)
        gemini4 = is_gemini4_model(model_name)
        self.last_error_hard = False
        self.last_error_reason = ''

        try:
            # Gemini 4/3 시리즈는 temperature 미지원(서버 무시)이므로 전송하지 않는다
            config_kwargs = {
                'max_output_tokens': self.max_tokens,
                'http_options': types.HttpOptions(
                    timeout=int(self.request_timeout * 1000)
                ),
            }

            if use_json_mode:
                config_kwargs['response_mime_type'] = 'application/json'

            if gemini4:
                # Gemini 4: thinking_level(low/medium/high/xhigh). 기본 high → 명시값 사용
                config_kwargs['thinking_config'] = types.ThinkingConfig(
                    thinking_level=self.thinking_level
                )
                logger.info(f"  thinking_level={self.thinking_level}")
            elif thinking:
                config_kwargs['thinking_config'] = types.ThinkingConfig(
                    thinking_budget=self.thinking_budget
                )
                logger.info(f"  thinking 모델, budget={self.thinking_budget}")

            mode_str = "JSON" if use_json_mode else "텍스트"
            think_str = "+thinking" if (thinking or gemini4) else ""
            logger.info(f"  호출: {model_name} [{mode_str}{think_str}]")

            if not self._prepare_api_call(model_name):
                return None

            response = self.client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )

            text = None

            try:
                if response and response.text:
                    text = response.text
            except Exception:
                pass

            if not text:
                try:
                    if response and response.candidates:
                        for candidate in response.candidates:
                            if candidate.content and candidate.content.parts:
                                for part in candidate.content.parts:
                                    if hasattr(part, 'text') and part.text:
                                        if hasattr(part, 'thought') and part.thought:
                                            continue
                                        text = part.text
                                        break
                            if text:
                                break
                except Exception as e:
                    logger.warning(f"  candidates 추출 실패: {e}")

            if text:
                logger.info(f"  ✅ 응답 수신: {len(text)}자")
                logger.info(f"  미리보기: {text[:150]}...")
                return text
            else:
                logger.warning(f"  ⚠️ 빈 응답")
                try:
                    if response:
                        feedback = getattr(response, 'prompt_feedback', None)
                        if feedback:
                            logger.warning(f"  prompt_feedback: {feedback}")
                except Exception:
                    pass
                return None

        except Exception as e:
            error_str = str(e)
            lower = error_str.lower()
            code = getattr(e, 'code', None)

            # 재시도해도 결과가 바뀌지 않는 오류 → 다음 모델로 즉시 이동
            if code == 429 or '429' in error_str:
                self._mark_hard_fail('할당량 초과')
            elif code == 403 or '403' in error_str or 'permission' in lower:
                self._mark_hard_fail('권한 없음')
            elif code == 404 or '404' in error_str or 'not found' in lower:
                self._mark_hard_fail('모델 없음')
            elif code == 401 or '401' in error_str or 'api key' in lower:
                self._mark_hard_fail('인증 실패')

            if self.last_error_hard:
                logger.error(f"  ❌ {self.last_error_reason} ({model_name}): {error_str[:200]}")
                return None

            if 'response_mime_type' in error_str:
                logger.warning(f"  ⚠️ JSON 모드 미지원 ({model_name}), 텍스트 모드로 전환")
                if use_json_mode:
                    return self._call_gemini(prompt, model_name, use_json_mode=False)
            elif ('thinking_config' in error_str or 'thinking_budget' in error_str
                  or 'thinking_level' in error_str):
                logger.warning(f"  ⚠️ thinking 설정 미지원, 제거 후 재시도")
                return self._call_gemini_simple(prompt, model_name, use_json_mode)
            else:
                logger.error(f"  ❌ API 오류 ({model_name}): {error_str[:200]}")

            return None

    def _call_gemini_simple(self, prompt, model_name, use_json_mode=True):
        """최소 설정으로 호출 (thinking_config 없이)"""
        self.last_error_hard = False
        self.last_error_reason = ''
        try:
            config_kwargs = {
                'max_output_tokens': self.max_tokens,
                'http_options': types.HttpOptions(
                    timeout=int(self.request_timeout * 1000)
                ),
            }
            if use_json_mode:
                config_kwargs['response_mime_type'] = 'application/json'

            if not self._prepare_api_call(model_name):
                return None

            response = self.client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )

            if response and response.text:
                logger.info(f"  ✅ 심플 모드 응답: {len(response.text)}자")
                return response.text
            return None

        except Exception as e:
            error_str = str(e)
            if 'response_mime_type' in error_str and use_json_mode:
                return self._call_gemini_simple(prompt, model_name, use_json_mode=False)
            code = getattr(e, 'code', None)
            if code == 429 or '429' in error_str:
                self._mark_hard_fail('할당량 초과')
            elif code == 403 or '403' in error_str:
                self._mark_hard_fail('권한 없음')
            logger.error(f"  ❌ 심플 모드도 실패: {error_str[:200]}")
            return None
    
    # ─── 해시태그 정제 ───
    
    def _parse_hashtags_to_list(self, raw):
        """해시태그를 어떤 형태든 리스트로 변환"""
        if isinstance(raw, list):
            result = []
            for item in raw:
                if isinstance(item, str):
                    for tag in item.split():
                        tag = tag.strip().strip(',')
                        if tag:
                            result.append(tag)
            return result
        
        if isinstance(raw, str):
            tags = re.split(r'[\s,]+', raw)
            return [t.strip() for t in tags if t.strip()]
        
        return []
    
    def _sanitize_hashtags(self, raw, limit, platform='instagram'):
        """
        해시태그 정제
        - 어떤 형태든 리스트로 변환
        - # 접두사 보장
        - 플랫폼/채널 전용 태그 제거
        - 틱톡에서는 #fyp 허용
        - 개수 제한 + 중복 제거
        """
        tags = self._parse_hashtags_to_list(raw)
        
        cleaned = []
        seen_lower = set()
        
        for tag in tags:
            if not tag.startswith("#"):
                tag = f"#{tag}"
            
            if len(tag) <= 1:
                continue
            
            tag_lower = tag.lower()
            
            if tag_lower in seen_lower:
                continue
            
            if platform == 'instagram':
                if tag_lower in PLATFORM_TAGS_TO_REMOVE:
                    logger.debug(f"  인스타 태그 제거: {tag}")
                    continue
            elif platform == 'tiktok':
                if tag_lower in PLATFORM_TAGS_TO_REMOVE and tag_lower not in TIKTOK_ALLOWED_TAGS:
                    logger.debug(f"  틱톡 태그 제거: {tag}")
                    continue
            
            seen_lower.add(tag_lower)
            cleaned.append(tag)
        
        return cleaned[:limit]
    
    def _deduplicate_cross_platform(self, ig_tags: list, tt_tags: list, max_overlap: int = 2) -> tuple:
        """
        인스타/틱톡 간 교차 중복 최소화
        - 인스타 태그는 그대로 유지
        - 틱톡에서 인스타와 겹치는 태그를 max_overlap개까지만 허용
        """
        ig_lower_set = set(tag.lower() for tag in ig_tags)
        
        overlap_count = 0
        filtered_tt = []
        removed = []
        
        for tag in tt_tags:
            if tag.lower() in ig_lower_set:
                overlap_count += 1
                if overlap_count <= max_overlap:
                    filtered_tt.append(tag)
                else:
                    removed.append(tag)
            else:
                filtered_tt.append(tag)
        
        if removed:
            logger.info(f"  교차 중복 제거 (틱톡에서): {removed}")
        
        return ig_tags, filtered_tt
    
    def _strip_hashtags_from_caption(self, caption, platform_name):
        """
        🆕 v6.3 캡션 본문에서 모든 #해시태그 완전 제거
        - 줄 전체가 해시태그 → 줄 삭제
        - 줄 끝에 해시태그 → 해시태그만 제거
        - 본문 중간 해시태그 → 해시태그만 제거
        모든 패턴 대응!
        """
        if not caption:
            return caption
        
        original = caption
        
        # 모든 #해시태그 단어 제거 (유니코드 대응: 한글/영문/숫자/언더스코어)
        caption = re.sub(r'#[^\s#]+', '', caption)
        
        # 연속 공백 정리
        caption = re.sub(r'[ \t]{2,}', ' ', caption)
        
        # 각 줄 앞뒤 공백 정리 + 빈줄 제거
        lines = [line.strip() for line in caption.split('\n')]
        lines = [line for line in lines if line]
        
        caption = '\n'.join(lines)
        
        if caption != original:
            logger.info(f"  ✂️ {platform_name} 캡션에서 해시태그 제거 완료")
        
        return caption
    
    def _normalize_sns_captions(self, data):
        """
        SNS 캡션 + 해시태그 최종 정규화 (v6.3)
        - ★ 캡션 본문에서 모든 해시태그 완전 제거 (줄끝/중간/전체줄 모두)
        - 인스타 해시태그: 정확히 5개 (플랫폼/채널 태그 제거)
        - 틱톡 해시태그: 5~7개 (#fyp 허용)
        - 인스타/틱톡 교차 중복 최소화 (최대 2개 겹침)
        - 캡션 기본값 보장
        - 최종 출력: 문자열 (' '.join)
        """
        
        # ★ [1단계] 캡션 본문에서 해시태그 완전 제거 (v6.3 핵심 변경)
        data['instagram_caption'] = self._strip_hashtags_from_caption(
            data.get('instagram_caption', ''), 'instagram'
        )
        data['tiktok_caption'] = self._strip_hashtags_from_caption(
            data.get('tiktok_caption', ''), 'tiktok'
        )
        
        # === [2단계] 인스타그램 해시태그 ===
        ig_raw = data.get('instagram_hashtags', [])
        ig_tags = self._sanitize_hashtags(ig_raw, INSTAGRAM_HASHTAG_LIMIT, platform='instagram')
        
        if len(ig_tags) < INSTAGRAM_HASHTAG_LIMIT:
            for default_tag in DEFAULT_HASHTAGS_KO:
                if default_tag.lower() not in {t.lower() for t in ig_tags}:
                    ig_tags.append(default_tag)
                if len(ig_tags) >= INSTAGRAM_HASHTAG_LIMIT:
                    break
        ig_tags = ig_tags[:INSTAGRAM_HASHTAG_LIMIT]
        
        # === [3단계] 틱톡 해시태그 ===
        tt_raw = data.get('tiktok_hashtags', [])
        tt_tags = self._sanitize_hashtags(tt_raw, TIKTOK_HASHTAG_LIMIT, platform='tiktok')
        
        # ★ 교차 중복 제거
        ig_tags, tt_tags = self._deduplicate_cross_platform(ig_tags, tt_tags, max_overlap=2)
        
        # 틱톡 부족하면 기본값에서 채움
        if len(tt_tags) < 5:
            ig_lower_set = set(t.lower() for t in ig_tags)
            tt_lower_set = set(t.lower() for t in tt_tags)
            for default_tag in TIKTOK_DEFAULT_HASHTAGS:
                if default_tag.lower() not in tt_lower_set:
                    if default_tag.lower() not in ig_lower_set or len(tt_tags) < 3:
                        tt_tags.append(default_tag)
                        tt_lower_set.add(default_tag.lower())
                if len(tt_tags) >= TIKTOK_HASHTAG_LIMIT:
                    break
        tt_tags = tt_tags[:TIKTOK_HASHTAG_LIMIT]
        
        # 로그
        data['instagram_hashtags'] = ig_tags
        data['tiktok_hashtags'] = tt_tags
        logger.info(f"  인스타 해시태그 ({len(ig_tags)}개): {ig_tags}")
        logger.info(f"  틱톡 해시태그 ({len(tt_tags)}개): {tt_tags}")
        
        overlap = set(t.lower() for t in ig_tags) & set(t.lower() for t in tt_tags)
        if overlap:
            logger.info(f"  인스타/틱톡 겹침: {len(overlap)}개 {overlap}")
        
        # === [4단계] 캡션 기본값 ===
        if not data.get('instagram_caption'):
            data['instagram_caption'] = (
                f"{data.get('hook', '🧠 당신의 뇌를 깨워보세요')}\n\n"
                f"{data.get('description', data.get('title', ''))}\n\n"
                f"👉 팔로우하고 매일 심리학 지식 받아가세요!"
            )
            logger.info("  인스타 캡션: 기본값 생성")
        
        if not data.get('tiktok_caption'):
            data['tiktok_caption'] = f"{data.get('hook', '🧠 뇌를 깨우는 30초')} 😳🧠"
            logger.info("  틱톡 캡션: 기본값 생성")

        # === [5단계] 블로그 홍보 문구 append ===
        data['instagram_caption'] = data['instagram_caption'].rstrip() + f"\n\n{BLOG_FOOTER_INSTAGRAM}"
        data['tiktok_caption'] = data['tiktok_caption'].rstrip() + f"\n{BLOG_FOOTER_TIKTOK}"
        logger.info("  📎 블로그 홍보 문구 추가 (인스타/틱톡)")
        
        # ★ 최종: 리스트 → 문자열 변환
        data['instagram_hashtags'] = ' '.join(ig_tags)
        data['tiktok_hashtags'] = ' '.join(tt_tags)
        
        return data
    
    # ─── 메인 생성 ───
    
    def generate(self, category_id=None, weekday=None, language='ko', save_history=True):
        """스크립트 생성 (v6.5 - 요일별 순차 지정 + 중복 체크)"""
        self._reset_job_budget()
        
        if category_id is None:
            category_id = self.config.get_category_id(weekday)
        
        logger.info(f"스크립트 생성 시작: 카테고리={category_id}, 언어={language}")
        
        template = self._load_prompt_template(category_id, language)
        previous_topics = self._get_previous_topics(category_id)
        
        # 요일별 순차 주제 선택
        selected_no, forced_topic, thumbnail_hook = self._select_sequential_topic(category_id)
        self.selected_no = selected_no
        self.selected_thumbnail_hook = thumbnail_hook

        # U23 C-2 수정: 포맷은 요일 기준 (weekday 없으면 KST 오늘 요일로 보정).
        # 주제 번호(no)는 소재 순환 전용으로 분리한다.
        if weekday is None:
            try:
                weekday = get_weekday()
            except Exception:
                weekday = None
        self.current_weekday = weekday
        self.current_format_slot = self._format_slot(selected_no, weekday)
        self._forced_topic_cache = forced_topic
        slot_names = {0: '해결형', 1: '자기진단형', 2: '이분법형'}
        logger.info(f"  포맷: {slot_names.get(self.current_format_slot, '?')} "
                    f"(weekday={weekday}, no={selected_no})")
        
        # 프롬프트 변수 치환
        prompt = template.replace('{previous_topics}', previous_topics)
        prompt = prompt.replace('{forced_topic}', forced_topic)
        prompt = prompt.replace('{thumbnail_hook}', thumbnail_hook)
        prompt = prompt.replace('{min_chars}', str(SCRIPT_MIN_CHARS))
        prompt = prompt.replace('{max_chars}', str(SCRIPT_MAX_CHARS))
        # A-1: 구형 플레이스홀더 {min}/{max}도 함께 치환 (긴 것 먼저 치환하므로 안전)
        prompt = prompt.replace('{min}', str(SCRIPT_MIN_CHARS))
        prompt = prompt.replace('{max}', str(SCRIPT_MAX_CHARS))
        # U23 C-2: 요일 기반 포맷 로테이션 (해결/진단/이분법 순환)
        prompt = prompt.replace('{video_format}', self._format_instruction(selected_no, weekday))
        # 중간 재후킹 문구: 고정 표현 대신 요일+번호로 로테이션
        prompt = prompt.replace('{rehook}', self._select_rehook(selected_no, weekday))
        
        # 마무리 CTA 지침: 댓글 유도를 필수에서 선택으로 내리고, 저장/공유 또는
        # 첫 훅을 되받는 루프형 마무리를 우선한다. 댓글 질문은 고정댓글(comment_cta)로 분리.
        # U2 단일원천 규칙: 나레이션 CTA는 full_script 마지막 1문장만. cta 필드는 그 문장의 그대로 복사.
        comment_instruction = (
            "\n\n## 추가 규칙 (마무리 CTA):\n"
            "6. full_script의 4단계(마무리)는 해결책의 결론과 자연스럽게 이어지는 1문장으로 끝내세요. 2문장 연속 CTA(예: 저장 요청+댓글 요청 붙이기)는 금지입니다.\n"
            "   - 우선순위: ① 첫 훅을 되받아 처음으로 자연스럽게 이어지는 루프형 마무리 ② 저장/공유 유도. 댓글 유도는 문맥상 자연스러울 때만 선택적으로 넣으세요.\n"
            "   - ⚠️ 댓글 유도 때문에 영상 끝이 질문으로 끊기거나 루프가 깨지면 넣지 마세요. 시청 완료율·재시청이 댓글보다 중요합니다.\n"
            "   - 예(루프형): '결국 당신을 지키는 건 이 한 문장입니다.' / 예(저장): '나중에 다시 찾아보려면 지금 저장해두세요.'\n"
            "   - \"cta\" 필드에는 full_script의 마지막 문장을 그대로 복사해서 담아주세요. (독립 생성 금지)\n"
            "   - \"comment_cta\" 필드에는 고정댓글용 2지선다 질문 1문장을 담아주세요. 예: '당신은 참는 쪽? 바로 말하는 쪽?' 이유 설명을 요구하지 마세요(초기 댓글 진입장벽). 이 문장은 full_script에 덧붙이지 마세요.\n"
            "   - hook은 첫 2초 안에 끝나는 15자 이내 1문장으로 쓰고, 인사·배경 설명 없이 인물/행동/인용으로 즉시 시작하세요.\n"
            "   - ⚠️ 중요: 맨 끝에서 갑자기 뜬금없이 튀어나오는 문장이 아니라, 해결책 설명의 결론과 자연스럽게 매끄럽게 연결되도록 문맥을 이어주세요."
        )

        # U2: 구형 런타임 패치 제거. 치환 대상 문자열이 현행 프롬프트 7종에 존재하지 않아
        # 한 번도 실행되지 않은 데드코드였음(A-2). 스키마는 프롬프트 7종에 직접 명시하므로 여기서 패치하지 않는다.
            
        if "## 출력 형식" in prompt:
            prompt = prompt.replace("## 출력 형식", comment_instruction + "\n\n## 출력 형식")
        else:
            prompt = prompt + "\n" + comment_instruction
        
        models = []
        seen = set()
        for m in [self.model_name] + self.fallback_models:
            if m not in seen:
                seen.add(m)
                models.append(m)
        
        logger.info(f"시도할 모델: {models}")
        
        result = None
        max_dedup_attempts = 2  # 중복 시 1회만 재생성
        started_at = time.monotonic()  # 전체 시도 예산 기준

        for dedup_attempt in range(max_dedup_attempts):
            if dedup_attempt > 0:
                logger.info(f"  🔄 중복 감지, 동일 소재로 재작성 시도: '{forced_topic}' (시도 {dedup_attempt+1})")

            for model_name in models:
                if self._job_budget_exhausted:
                    break
                if self._budget_exceeded(started_at):
                    logger.error(f"⏱ 전체 시도 예산 {self.max_total_seconds}초 초과 → 모델 시도 중단")
                    break

                logger.info(f"\n{'─'*50}")
                logger.info(f"📡 모델: {model_name}")
                logger.info(f"{'─'*50}")

                model_hard_fail = False

                for attempt in range(self.retry_count):
                    if self._budget_exceeded(started_at):
                        logger.error(f"⏱ 전체 시도 예산 {self.max_total_seconds}초 초과 → 중단")
                        break

                    logger.info(f"[시도 {attempt+1}/{self.retry_count}] JSON 모드")

                    raw = self._call_gemini(prompt, model_name, use_json_mode=True)

                    if raw:
                        parsed = safe_json_loads(raw)
                        if parsed and self._validate_script(parsed):
                            result = parsed
                            break
                        else:
                            logger.warning(f"  파싱/검증 실패 (응답 {len(raw)}자)")
                    elif self.last_error_hard:
                        # 401/403/404/429: 같은 모델 재시도는 시간 낭비 → 다음 모델로
                        logger.warning(f"  ⛔ {self.last_error_reason} → 재시도 없이 다음 모델로")
                        model_hard_fail = True
                        break

                    if attempt < self.retry_count - 1:
                        delay = self.config.get('gemini', 'retry_delay', default=10)
                        logger.info(f"  {delay}초 대기...")
                        time.sleep(delay)

                if result:
                    break
                if model_hard_fail:
                    time.sleep(1)
                    continue
                if self._job_budget_exhausted:
                    break
                if self._budget_exceeded(started_at):
                    break

                logger.info(f"[텍스트 모드] 재시도")
                raw = self._call_gemini(prompt, model_name, use_json_mode=False)

                if raw:
                    parsed = safe_json_loads(raw)
                    if parsed and self._validate_script(parsed):
                        result = parsed
                        break
                    logger.warning(f"  파싱/검증 실패 (텍스트 응답 {len(raw)}자)")
                elif self.last_error_hard:
                    logger.warning(f"  ⛔ {self.last_error_reason} → 다음 모델로")

                logger.warning(f"  모델 {model_name} 실패, 다음 모델로...")
                time.sleep(3)

            if result:
                # 🆕 v6.5: 제목 중복 체크
                if self._is_duplicate_title(result, category_id):
                    logger.warning(f"  ⚠️ 제목 중복 감지: '{result.get('title', '')}'")
                    result = None  # 재생성
                    continue
                break  # 중복 아니면 완료
            logger.error("  ⛔ 모든 모델 실패 → 중복 라운드 재시도 없이 종료")
            break

        if not result:
            elapsed = int(time.monotonic() - started_at)
            logger.error(f"❌ 모든 모델에서 실패! (총 {elapsed}초 소요)")
            raise Exception("스크립트 생성 실패: 사용 가능한 모델 없음")
        
        # 순차 정보와 썸네일 훅 강제 삽입 (검증 실패 시 기획안 문구로 폴백)
        result['no'] = self.selected_no
        result['thumbnail_hook'] = self._validate_thumbnail_hook(
            result.get('thumbnail_hook', ''), self.selected_thumbnail_hook
        )
        
        logger.info(f"\n✅ 스크립트 생성 성공!")
        logger.info(f"  제목: {result.get('title', '')}")
        logger.info(f"  지정 소재: {forced_topic} (No. {result.get('no')})")
        logger.info(f"  썸네일 후킹: {result.get('thumbnail_hook')}")
        logger.info(f"  스크립트: {result.get('full_script', '')[:80]}...")
        logger.info(f"  검색 키워드: {result.get('search_keywords', [])}")
        logger.info(f"  인스타 캡션: {'있음' if result.get('instagram_caption') else '기본값'}")
        logger.info(f"  인스타 해시태그: {result.get('instagram_hashtags', '')} ")
        logger.info(f"  틱톡 캡션: {'있음' if result.get('tiktok_caption') else '기본값'}")
        logger.info(f"  틱톡 해시태그: {result.get('tiktok_hashtags', '')}")
        
        if save_history:
            self._save_history(category_id, result)
        else:
            logger.info("🚫 히스토리 저장 건너뜀 (--no-history)")
        return result
    
    # ─── 검증 ───
    
    def _validate_thumbnail_hook(self, hook, fallback):
        """
        썸네일 후킹 문구 검증 및 정제 (v6.6)
        - 템플릿 잔여물/이모지/특수문자 제거
        - 길이 6~18자 (줄바꿈 제외) 검증
        - 마침표/느낌표로 끝나는 서술형 문구 거부
        - 기획안(정적) hook과 동일한 단순 복붙 거부
        - 품질은 프롬프트 정교화 + 기획안 데이터로 1회에 잡는다 (원칙: 재생성 호출 금지)
        
        Returns:
            str: 정제된 hook. 유효하지 않으면 fallback(기획안 문구) 반환
        """
        if not hook:
            return fallback
        
        # 템플릿 잔여물 제거/거부 (strip 이전에 검사해야 { } 제거 전에 감지)
        if '{thumbnail_hook}' in hook or '지정된 썸네일' in hook or '참고용' in hook:
            return fallback
        
        hook = hook.strip().strip('"\'()[]{}👉 \t\n')
        
        # 이모지 및 특수문자 제거
        hook = re.sub(
            r'[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F02F'
            r'\U0001F900-\U0001F9FF\u200d\ufe0f\u2190-\u21FF\u2B00-\u2BFF]',
            '', hook
        )
        
        # 줄바꿈/공백 정리
        lines = [ln.strip() for ln in hook.split('\n') if ln.strip()]
        if not lines:
            return fallback
        hook = '\n'.join(lines)
        flat = hook.replace('\n', '').replace(' ', '')
        
        # 길이 검증 (6~18자)
        if not (6 <= len(flat) <= 18):
            logger.warning(f"  ⚠️ 후킹 길이 부적합 ({len(flat)}자): '{flat}'")
            return fallback
        
        # 마침표/느낌표로 끝나는 서술형 문구 거부 (호기심을 남기지 않음)
        if flat.rstrip().endswith(('.', '!', '~')):
            logger.warning(f"  ⚠️ 후킹이 서술형/종결형: '{flat}'")
            return fallback
        
        # 기획안(정적) hook과 동일하면 단순 복붙으로 판단
        fallback_flat = fallback.replace('\n', '').replace(' ', '') if fallback else ''
        if fallback_flat and flat == fallback_flat:
            logger.warning(f"  ⚠️ 후킹이 기획안 문구와 동일 (단순 복붙): '{flat}'")
            return fallback
        
        return hook
    
    def _has_dangling_ending(self, text):
        """
        스크립트가 매달린 접속사/불완결 어미로 끝나는지 검사
        - '왜냐하면', '그래서', '그런데', '하지만' 등 접속사로 끝나면 불완결
        - '~며', '~니까', '~면' 같은 이어지는 어미로 끝나면 불완결
        """
        if not text:
            return False
        end = text.strip()

        dangling_connectors = (
            '왜냐하면', '그래서', '그런데', '하지만', '그렇다면',
            '따라서', '결국', '즉', '그리고', '그러나', '때문에',
            '덕분에', '이라서', '니까', '라서',
        )
        if any(end.endswith(c) for c in dangling_connectors):
            return True

        incomplete_endings = (
            '하며', '하면서', '면서', '니까요', '는데요',
            '면 좋겠', '이니까', '으니까',
        )
        if any(end.endswith(c) for c in incomplete_endings):
            return True

        return False

    @staticmethod
    def _is_cta_sentence(sentence):
        """참여 유도 문장인지 판정한다.

        '기억 저장 효율'처럼 정보성으로 쓰인 '저장'을 CTA로 오인해
        정상 대본을 거부하던 문제를 막기 위해 요청 표현을 함께 본다.
        """
        if not sentence:
            return False
        if '남겨' in sentence:
            return True
        if '댓글' in sentence and re.search(
                r'(남겨|달아|알려|써|적어|공유|해\s*주|하세요|주세요)', sentence):
            return True
        if '저장' in sentence and re.search(
                r'(해\s*두|해두|하세요|주세요|눌러|버튼)', sentence):
            return True
        if '공유' in sentence and re.search(
                r'(해\s*주|해주|하세요|주세요|눌러)', sentence):
            return True
        return False

    def _validate_script(self, data):
        """스크립트 검증 (v6.3 - 캡션 해시태그 완전 제거)"""
        if not isinstance(data, dict):
            logger.warning("검증 실패: dict 아님")
            return False
        
        title = data.get('title', '')
        # 개행 등 공백 정규화 (제목에 \n이 포함되지 않도록)
        # 실제 줄바꿈 + 리터럴 '\n' 문자열 모두 공백으로 치환 후 정규화
        title = str(title).replace('\\n', ' ').replace('\n', ' ')
        title = ' '.join(title.split())
        # U37: 맨 뒤 범용 영어 괄호 제거 (리젝 없이 strip — 관련 용어는 유지)
        # 예: "어색한 사람과 단둘이 있을 때 (Psychology)" → 괄호 제거
        #     "연애심리 미칠듯이 빠져드는 뇌의 비밀 (Limerence)" → 유지
        m = re.search(r'\s*\(([^()]*)\)\s*$', title)
        if m:
            inner_norm = re.sub(r'[\s\-_]+', '', m.group(1).lower())
            if inner_norm in GENERIC_TITLE_EN_PAREN:
                title = title[:m.start()].rstrip()
                logger.info(f"  제목 범용영어 괄호 제거: '({m.group(1)})'")
        data['title'] = title
        if not title or len(title) < 2:
            logger.warning(f"검증 실패: title 없음")
            return False

        # 영어 괄호는 검색 유입용으로 유지한다. 한글 본문/전체 길이만 경고한다.
        # 문맥 손상을 막기 위해 자동 절단은 하지 않고, 초과 시 로그로 추적한다.
        m_en = re.search(r'\s*\(([A-Za-z][^()]*)\)\s*$', title)
        title_body = title[:m_en.start()].rstrip() if m_en else title
        if len(title_body) > TITLE_BODY_MAX_CHARS:
            logger.warning(
                f"  ⚠️ 제목 본문 {len(title_body)}자 > {TITLE_BODY_MAX_CHARS}자: '{title_body}'"
            )
        if len(title) > TITLE_MAX_CHARS:
            logger.warning(
                f"  ⚠️ 제목 전체 {len(title)}자 > {TITLE_MAX_CHARS}자: '{title}'"
            )
        
        # full_script 복구
        script = data.get('full_script', '')
        if not script or len(script) < 10:
            hook = data.get('hook', '')
            body = data.get('body', '')
            cta = data.get('cta', '')
            combined = f"{hook} {body} {cta}".strip()
            
            if len(combined) >= 10:
                data['full_script'] = combined
                script = combined
                logger.info(f"  full_script 복구: {len(script)}자")
            else:
                logger.warning(f"검증 실패: 스크립트 부족")
                return False
        
        # ─── 글자수 심한 초과 시 재생성 ───
        script_len = len(data['full_script'])
        if script_len > SCRIPT_MAX_CHARS + 100:
            logger.warning(f"  ❌ 스크립트 심한 초과: {script_len}자 (기준: {SCRIPT_MAX_CHARS}자, +100자 이상)")
            return False

        # ─── 매달린 접속사/불완결 마무리 거부 (재생성 유도) ───
        if self._has_dangling_ending(data['full_script']):
            logger.warning(f"  ❌ 스크립트가 접속사/불완결로 마무리됨: ...{data['full_script'][-40:]}")
            return False

        # ─── 상투적 재후킹 표현 반복 거부 (재생성 유도) ───
        # "하지만 ~ 따로 있습니다"가 거의 모든 영상에 반복되던 문제 방지.
        for bad in OVERUSED_REHOOK_PATTERNS:
            if bad in data['full_script']:
                logger.warning(f"  ❌ 상투적 재후킹 표현 반복: '{bad}'")
                return False

        # ─── 해결형/이분법 슬롯에서 열거형 나열 거부 (재생성 유도) ───
        # 자기진단형(slot 1)에서만 3가지 나열 허용. 그 외 슬롯에서 모델이
        # 관성적으로 "첫째/둘째/셋째, N가지"를 쓰면 거부한다. 숫자 자체
        # (24시간, 30% 등)는 허용하므로 _has_forbidden_listicle은 마커만 본다.
        # forced_topic 자체가 N가지 소재면(372개 중 7개) 주제 우선으로 통과시킨다.
        try:
            slot = getattr(self, 'current_format_slot', None)
            if slot is None:
                slot = self._format_slot(getattr(self, 'selected_no', 0),
                                         getattr(self, 'current_weekday', None))
        except Exception:
            slot = 0
        if slot in (0, 2) and self._has_forbidden_listicle(data['full_script']):
            try:
                forced = getattr(self, '_forced_topic_cache', '')
            except Exception:
                forced = ''
            if not (forced and re.search(r'[2-9]\s*가지', str(forced))):
                logger.warning(f"  ❌ 해결/이분법 슬롯에 열거형 나열: ...{data['full_script'][-60:]}")
                return False

        # 기본값 채우기
        if not data.get('hook'):
            data['hook'] = script[:50]
        if not data.get('body'):
            data['body'] = script
        if not data.get('cta'):
            # 댓글 CTA를 나레이션에 강제하지 않는다. cta가 비면 대본 마지막 문장을 그대로 쓴다.
            tail = [s.strip() for s in re.split(r'[.!?\n]+', data['full_script']) if s.strip()]
            data['cta'] = tail[-1] if tail else ''
        if not data.get('description'):
            data['description'] = title
        else:
            data['description'] = str(data['description']).replace('\\n', ' ').replace('\n', ' ')
            data['description'] = ' '.join(data['description'].split())
        
        # ─── 검색 키워드 (다중) ───
        if not data.get('search_keywords'):
            single = data.get('search_keyword', '')
            if single:
                data['search_keywords'] = [
                    single,
                    'abstract dark background',
                    'cinematic light'
                ]
                logger.info(f"  search_keywords: search_keyword에서 변환 → {data['search_keywords']}")
            else:
                data['search_keywords'] = [
                    'psychology brain',
                    'abstract dark background',
                    'cinematic light'
                ]
                logger.info(f"  search_keywords: 기본값 생성")
        
        if isinstance(data['search_keywords'], str):
            data['search_keywords'] = [data['search_keywords'], 'abstract dark background', 'cinematic light']
            logger.info(f"  search_keywords: 문자열→리스트 변환")
        
        if not data['search_keywords']:
            data['search_keywords'] = ['psychology brain', 'abstract dark background', 'cinematic light']
        
        data['search_keyword'] = data['search_keywords'][0]
        
        # ─── CTA (댓글/저장/공유 유도) 보장 및 대본 연동 (U2 단일원천) ───
        # 참여 전용 키워드로만 판정한다. 일반 서술어(생각/경험/어느/해보세요)는 제외 (A-7).
        CTA_PARTICIPATION_KEYWORDS = ('댓글', '공유', '저장', '남겨')
        comment_cta = data.get('comment_cta', '').strip()
        cta = data.get('cta', '').strip()

        # 나레이션에는 cta만 사용한다. comment_cta는 고정댓글용으로 분리해
        # 대본에 이어붙이지 않는다(댓글 유도 선택화).
        target_cta = cta
        data['cta'] = cta
        # 고정댓글 문구가 없으면 비워 둔다(나레이션 마지막 문장을 질문처럼 재사용하지 않음).
        data['comment_cta'] = comment_cta

        # 더블CTA 검출: 끝 3토막 중 참여 키워드 포함 문장이 2개면 재생성 (U2).
        # '?'로 질문+요청이 갈라지는 관용형(어느 유형인가요? 댓글로~)을 고려해 3토막을 본다.
        tail_sentences = [s.strip() for s in re.split(r'[.!?\n]+', data['full_script']) if s.strip()][-3:]
        cta_sentence_count = sum(1 for s in tail_sentences if self._is_cta_sentence(s))
        if cta_sentence_count >= 2:
            logger.warning(f"  ❌ 대본 끝에 CTA 2연타: ...{data['full_script'][-60:]}")
            return False

        # full_script 마무리에 CTA가 잘 통합되어 있는지 검사
        has_cta_in_script = False
        if cta and cta in data['full_script']:
            has_cta_in_script = True
        elif comment_cta and comment_cta in data['full_script']:
            has_cta_in_script = True
        else:
            if any(kw in data['full_script'][-90:] for kw in CTA_PARTICIPATION_KEYWORDS):
                # 패러프레이즈 CTA가 이미 있으면 덧붙이지 않고 나레이션을 진실로 삼는다 (더블 방지).
                has_cta_in_script = True
                last_sentence = tail_sentences[-1] if tail_sentences else ''
                if last_sentence:
                    data['cta'] = last_sentence

        # full_script에 CTA 문구가 누락되어 있을 때만 target_cta를 결합 (단일 1문장)
        if not has_cta_in_script and target_cta:
            data['full_script'] = data['full_script'].rstrip() + ' ' + target_cta
            logger.info(f"  CTA 대본 반영 (이어붙임): {target_cta[:40]}...")
        
        logger.info(f"  댓글/참여 CTA: {data.get('cta', '없음')}")
        logger.info(f"  최종 full_script: ...{data['full_script'][-60:]}")

        # ─── ★ SNS 캡션 + 해시태그 정규화 (v6.3) ───
        data = self._normalize_sns_captions(data)
        
        # 순차 연동 정보 및 썸네일 후킹 주입 (검증 실패 시 기획안 문구로 폴백)
        data['no'] = self.selected_no
        data['thumbnail_hook'] = self._validate_thumbnail_hook(
            data.get('thumbnail_hook', ''), self.selected_thumbnail_hook
        )
        
        ig_count = len(data['instagram_hashtags'].split()) if isinstance(data['instagram_hashtags'], str) else len(data['instagram_hashtags'])
        tt_count = len(data['tiktok_hashtags'].split()) if isinstance(data['tiktok_hashtags'], str) else len(data['tiktok_hashtags'])
        logger.info(f"검증 ✅: '{title}' ({len(data['full_script'])}자, "
                f"{len(data['search_keywords'])}키워드, "
                f"IG#{ig_count} TT#{tt_count})")
        return True

    def _is_duplicate_title(self, result, category_id):
        """
        제목 중복 체크 (U20 A-6 개선)
        - 불용어 제외 실질 토큰 3개 이상 겹치면 중복 (기존 오탐 완화)
        - 숫자 토큰(43만 등) 공유 + 실질 토큰 2개 이상이면 중복 (D-1형 과소탐 보완)
        """
        new_title = result.get('title', '').lower()

        history = self._load_history()
        previous = history.get('topics', [])
        same_cat = [t for t in previous if t.get('category') == category_id]
        recent_titles = [t.get('title', '').lower() for t in same_cat[-30:]]

        def content_tokens(text):
            return {w for w in re.findall(r'[가-힣a-z]{2,}', text)} - DEDUP_STOPWORDS

        def number_tokens(text):
            # 단위 결합형(43만, 24시간, 3초) 또는 2자리 이상 bare 숫자. 한 자리 bare 숫자는 제외.
            return set(re.findall(
                r'\d+\s*(?:만|시간|초|분|일|주|월|년|%|배|가지|개|명|원|시)|\b\d{2,}\b',
                text))

        def flat(text):
            return re.sub(r'\s+', '', text)

        new_words = content_tokens(new_title)
        new_nums = number_tokens(new_title)

        for old_title in recent_titles:
            if flat(old_title) == flat(new_title):
                logger.warning(f"  제목 완전일치: '{old_title}'")
                return True
            old_words = content_tokens(old_title)
            overlap = new_words & old_words
            if len(overlap) >= 3:
                logger.warning(f"  제목 겹침: {overlap} (기존: '{old_title}')")
                return True
            if (new_nums & number_tokens(old_title)) and len(overlap) >= 1:
                logger.warning(f"  제목 겹침(숫자+토큰): {overlap} (기존: '{old_title}')")
                return True

        return False
    
