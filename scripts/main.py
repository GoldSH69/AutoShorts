#!/usr/bin/env python3
"""
뇌를 깨우는 30초 - 메인 오케스트레이터 v3.1

1. 설정 로드
2. 스크립트 생성 (Gemini) → 키워드 3개
3. TTS 음성 생성 (gTTS) → 자동 배속 + 세그먼트 타이밍
4. 배경 영상 다운로드 (Pexels) → 3~4개
5. 자막 생성 (ASS) → TTS 타이밍 기반 싱크
6. 영상 합성 (FFmpeg) → 다중 배경 전환 + 페이드
7. YouTube 업로드 (옵션)
8. 텔레그램 알림
"""

import os
import sys
import traceback
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from utils import (
    logger, setup_logging, get_project_root, get_output_dir,
    get_today_str, get_weekday, get_weekday_name_ko,
    select_bgm, ensure_dir, read_json
)
from config_loader import Config, parse_args
from script_generator import ScriptGenerator
from tts_generator import TTSGenerator
from video_downloader import VideoDownloader
from subtitle_generator import SubtitleGenerator
from video_composer import VideoComposer
from youtube_uploader import YouTubeUploader, generate_upload_metadata
from telegram_notifier import TelegramNotifier


def already_generated_today(config):
    """오늘(KST) 날짜의 생성 기록이 히스토리에 있는지 확인한다."""
    history_config = config.get_history_config()
    history_file = get_project_root() / history_config.get('file', 'history/generated_topics.json')
    history = read_json(history_file)
    today = get_today_str()
    return any(topic.get('date') == today for topic in history.get('topics', []))


def main():
    """메인 실행 함수"""
    
    # ─── Step 0: 초기화 ───
    args = parse_args()
    
    if args.debug:
        setup_logging(level=10)
    
    logger.info("=" * 60)
    logger.info("🧠 뇌를 깨우는 30초 - YouTube Shorts 자동화 v3.1")
    logger.info("=" * 60)
    
    config_path = args.config
    if config_path:
        config = Config(config_path)
    else:
        config = Config()
    
    # 예약 게시 명령행 인자 오버라이드
    if args.schedule:
        if 'upload' not in config._data:
            config._data['upload'] = {}
        if 'youtube' not in config._data['upload']:
            config._data['upload']['youtube'] = {}
        if 'scheduling' not in config._data['upload']['youtube']:
            config._data['upload']['youtube']['scheduling'] = {}
        config._data['upload']['youtube']['scheduling']['enabled'] = True
        logger.info("⏰ 예약 게시 설정 강제 활성화 (--schedule)")
    elif args.no_schedule:
        if 'upload' in config._data and 'youtube' in config._data['upload'] and 'scheduling' in config._data['upload']['youtube']:
            config._data['upload']['youtube']['scheduling']['enabled'] = False
            logger.info("⏰ 예약 게시 설정 강제 비활성화 (--no-schedule)")
    
    language = args.language
    
    # 🆕 히스토리 저장 여부
    save_history = not args.no_history
    if not save_history:
        logger.info("🚫 히스토리 저장 OFF (--no-history)")
    
    # 오늘(KST) 이미 생성된 기록이 있으면 예약 중복 실행을 건너뜀
    if args.skip_if_done_today and save_history and already_generated_today(config):
        logger.info(f"⏭️ 오늘({get_today_str()}) 이미 생성된 기록이 있어 실행을 건너뜁니다.")
        github_output = os.environ.get('GITHUB_OUTPUT')
        if github_output:
            with open(github_output, 'a') as f:
                f.write("skipped=true\n")
        return
    
    if not config.is_channel_enabled(language):
        logger.warning(f"채널이 비활성화 상태입니다: {language}")
        return
    
    if args.weekday is not None:
        weekday = args.weekday
    else:
        weekday = get_weekday()
    
    # 카테고리 결정
    category_override = None
    if args.category and args.category != 'auto':
        category_override = args.category
        
        found = False
        for day_num in range(7):
            cat = config.get_today_category(day_num)
            if cat.get('id') == category_override:
                weekday = day_num
                found = True
                logger.info(f"  카테고리 '{category_override}' → 요일 {day_num}")
                break
        
        if not found:
            logger.warning(f"  ⚠️ 카테고리 '{category_override}'가 config에 없음!")
            logger.warning(f"  등록된 카테고리: {[config.get_today_category(d).get('id') for d in range(7)]}")
    
    category_id = category_override if category_override else config.get_category_id(weekday)
    category_name = config.get_category_name(weekday, language)
    category_emoji = config.get_category_emoji(weekday)
    
    logger.info(f"📅 날짜: {get_today_str()} ({get_weekday_name_ko()})")
    logger.info(f"🌐 언어: {language}")
    logger.info(f"📂 카테고리: {category_emoji} {category_name} ({category_id})")
    logger.info(f"📝 히스토리: {'저장' if save_history else '저장 안함 (테스트)'}")
    
    output_dir = get_output_dir()
    date_str = get_today_str()
    base_name = f"{date_str}_{language}_{category_id}"
    
    narration_path = str(output_dir / f"{base_name}_narration.mp3")
    bg_dir = str(output_dir / "backgrounds")
    subtitle_path = str(output_dir / f"{base_name}_subtitle.ass")
    output_video_path = str(output_dir / f"{base_name}_final.mp4")
    
    ensure_dir(Path(bg_dir))
    
    notifier = TelegramNotifier(config)
    
    script_data = None
    video_duration = None
    upload_result = None
    
    try:
        # ─── Step 1: 스크립트 생성 ───
        logger.info("")
        logger.info("📝 Step 1: 스크립트 생성 (Gemini)")
        logger.info("-" * 40)
        
        generator = ScriptGenerator(config)
        script_data = generator.generate(
            category_id=category_id,
            weekday=weekday,
            language=language,
            save_history=save_history,
        )
        
        logger.info(f"  제목: {script_data.get('title', '')}")
        logger.info(f"  순차 번호: {script_data.get('no', '')} / 30")
        logger.info(f"  썸네일 후킹: {script_data.get('thumbnail_hook', '')}")
        logger.info(f"  스크립트: {script_data.get('full_script', '')[:80]}...")
        
        # 키워드 확인
        search_keywords = script_data.get('search_keywords', [])
        search_keyword = script_data.get('search_keyword', 'abstract background')
        if not search_keywords:
            search_keywords = [search_keyword]
        logger.info(f"  검색 키워드: {search_keywords}")
        
        # ─── Step 2: TTS 음성 생성 ───
        logger.info("")
        logger.info("🔊 Step 2: TTS 음성 생성 (Edge TTS + 요일별 음성)")
        logger.info("-" * 40)
        
        tts = TTSGenerator(config, category_id=category_id)
        
        tts_result = tts.generate(
            text=script_data['full_script'],
            output_path=narration_path,
            language=language,
        )
        
        narration_path = tts_result[0]
        narration_duration = tts_result[1]
        timed_segments = tts_result[2] if len(tts_result) > 2 else None
        
        logger.info(f"  나레이션 길이: {narration_duration:.1f}초")
        if timed_segments:
            logger.info(f"  실측 타이밍: {len(timed_segments)}개 세그먼트")
        
        # ─── Step 3: 배경 영상 다운로드 (다중) ───
        logger.info("")
        logger.info("🎥 Step 3: 배경 영상 다운로드 (Pexels × 3~4개)")
        logger.info("-" * 40)
        
        downloader = VideoDownloader(config)
        
        bg_count = config.get('background', 'count', default=4)
        
        try:
            background_paths = downloader.download_multiple(
                search_keywords=search_keywords,
                output_dir=bg_dir,
                category_id=category_id,
                count=bg_count,
            )
            logger.info(f"  배경 영상: {len(background_paths)}개 다운로드")
        except Exception as e:
            logger.warning(f"  다중 다운로드 실패: {e}")
            logger.info("  단일 영상 다운로드로 폴백...")
            single_bg = str(output_dir / f"{base_name}_background.mp4")
            downloader.download(
                search_keyword=search_keywords[0] if search_keywords else 'abstract background',
                output_path=single_bg,
                category_id=category_id,
            )
            background_paths = [single_bg]
        
        # ─── Step 4: 자막 생성 (TTS 타이밍 기반) ───
        logger.info("")
        logger.info("📄 Step 4: 자막 생성 (음성 싱크)")
        logger.info("-" * 40)
        
        sub_gen = SubtitleGenerator(config)
        # 요약 카드 종료 시점을 실제 영상 길이와 맞추기 위해 합성기를 먼저 생성
        composer = VideoComposer(config)
        target_video_duration = composer.calc_target_duration(narration_duration)
        logger.info(f"  최종 영상 길이(예정): {target_video_duration:.1f}초")

        # U33: 요약 카드 폐지 (U22 C-3 철회) — 끝부분 잘림/작은 글자/짧은 노출로 가독성 확보 불가.
        # 자막 생략 경로(summary_lines=None)를 사용하므로 생성기/합성기 로직은 유지.
        summary_lines = None
        subtitle_path = sub_gen.generate(
            output_path=subtitle_path,
            language=language,
            total_duration=narration_duration,
            timed_segments=timed_segments,
            thumbnail_hook=script_data.get('thumbnail_hook', ''),
            summary_lines=summary_lines,
            video_duration=target_video_duration,
        )
        
        # ─── Step 5: BGM 선택 ───
        logger.info("")
        logger.info("🎵 Step 5: BGM 선택")
        logger.info("-" * 40)
        
        bgm_config = config.get_bgm_config()
        bgm_enabled = bgm_config.get('enabled', True)
        
        if bgm_enabled:
            bgm_dir_path = str(get_project_root() / bgm_config.get('directory', 'assets/music'))
            bgm_path = select_bgm(category_id, bgm_dir_path)
            
            if bgm_path:
                logger.info(f"  BGM: {Path(bgm_path).name}")
            else:
                logger.info("  BGM: 파일 없음 (나레이션만 사용)")
        else:
            bgm_path = None
            logger.info("  🔇 BGM 비활성화 (config: bgm.enabled=false)")
            logger.info("  → 틱톡 라이트 호환 모드 (무음 BGM)")

        # ─── Step 6: 영상 합성 (다중 배경) ───
        logger.info("")
        logger.info("🎬 Step 6: 영상 합성 (다중 배경 전환)")
        logger.info("-" * 40)
        
        # composer는 Step 4에서 생성됨 (자막 요약 카드 길이 계산과 동일 인스턴스 사용)
        output_video_path, video_duration = composer.compose(
            background_paths=background_paths,
            narration_path=narration_path,
            subtitle_path=subtitle_path,
            output_path=output_video_path,
            bgm_path=bgm_path,
            narration_duration=narration_duration,
        )
        
        logger.info(f"  최종 영상: {output_video_path}")
        logger.info(f"  영상 길이: {video_duration:.1f}초")
        
        # ─── Step 7: YouTube 업로드 ───
        metadata = None
        if script_data:
            try:
                metadata = generate_upload_metadata(
                    script_data=script_data,
                    config=config,
                    language=language,
                    weekday=weekday,
                )
            except Exception as e:
                logger.error(f"  ❌ 메타데이터 생성 오류: {e}")

        if not args.skip_upload and not args.dry_run:
            logger.info("")
            logger.info("📤 Step 7: YouTube 업로드")
            logger.info("-" * 40)
            
            if config.is_youtube_upload_enabled():
                try:
                    uploader = YouTubeUploader(config)
                    
                    if uploader.enabled and metadata:
                        logger.info(f"  제목: {metadata['title']}")
                        logger.info(f"  태그: {len(metadata['tags'])}개")
                        
                        upload_result = uploader.upload(
                            video_path=output_video_path,
                            title=metadata['title'],
                            description=metadata['description'],
                            tags=metadata['tags'],
                            language=language,
                        )
                        
                        if upload_result:
                            logger.info(f"  ✅ 업로드 성공: {upload_result['url']}")
                            # U9 E-1: 성과 수집용 video_id를 히스토리에 보충 기록 (실패해도 무시)
                            try:
                                generator.update_history_video_id(
                                    category_id, script_data.get('no'),
                                    upload_result.get('video_id', ''))
                            except Exception as e:
                                logger.warning(f"  히스토리 video_id 기록 실패 (무시): {e}")
                        else:
                            logger.warning("  ⚠️ 업로드 실패 (영상은 생성됨)")
                    else:
                        logger.warning("  ⚠️ YouTube 인증 실패, 업로드 건너뜀")
                        
                except Exception as e:
                    logger.error(f"  ❌ 업로드 오류: {e}")
                    logger.info("  영상은 정상 생성됨, 수동 업로드 가능")
            else:
                logger.info("  YouTube 업로드 비활성화 (수동 업로드 모드)")
        else:
            logger.info("")
            logger.info("⏭️ Step 7: YouTube 업로드 건너뜀")
        
        # ─── Step 8: 텔레그램 알림 ───
        if not args.skip_telegram:
            logger.info("")
            logger.info("📱 Step 8: 텔레그램 알림")
            logger.info("-" * 40)
            
            notifier.send_success(
                video_path=output_video_path,
                script_data=script_data,
                upload_result=upload_result,
                video_duration=video_duration,
                language=language,
                weekday=weekday,
                bgm_enabled=bgm_enabled,
                youtube_metadata=metadata,
            )
        
        # ─── 완료 ───
        logger.info("")
        logger.info("=" * 60)
        logger.info("✅ 모든 작업 완료!")
        logger.info(f"  📝 제목: {script_data.get('title', '')}")
        logger.info(f"  ⏱ 길이: {video_duration:.1f}초")
        logger.info(f"  🎥 배경: {len(background_paths)}개 영상 사용")
        logger.info(f"  📁 파일: {output_video_path}")
        logger.info(f"  📝 히스토리: {'저장됨' if save_history else '저장 안함 (테스트)'}")
        if upload_result:
            logger.info(f"  🔗 URL: {upload_result['url']}")
        logger.info("=" * 60)
        
        # GitHub Actions 출력
        github_output = os.environ.get('GITHUB_OUTPUT')
        if github_output:
            with open(github_output, 'a') as f:
                f.write(f"video_path={output_video_path}\n")
                f.write(f"video_duration={video_duration}\n")
                f.write(f"title={script_data.get('title', '')}\n")
                if upload_result:
                    f.write(f"video_url={upload_result['url']}\n")
        
    except Exception as e:
        logger.error("")
        logger.error("=" * 60)
        logger.error(f"❌ 오류 발생: {e}")
        logger.error(traceback.format_exc())
        logger.error("=" * 60)
        
        if not args.skip_telegram:
            try:
                notifier.send_failure(
                    error_message=str(e),
                    language=language,
                    weekday=weekday,
                )
            except Exception:
                logger.error("텔레그램 알림도 실패")
        
        sys.exit(1)


if __name__ == '__main__':
    main()
