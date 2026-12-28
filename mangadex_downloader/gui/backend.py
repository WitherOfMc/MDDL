"""Everything the GUI needs from the downloader. No Tkinter in here."""

import importlib.util
import itertools
import os
import re

from ..chapter import Chapter, iter_chapters_feed
from ..config import config, env
from ..config.config import _conf
from ..downloader import FileDownloader
from ..format import get_format
from ..iterator import IteratorManga
from ..language import Language
from ..manga import ContentRating, Manga
from ..path.op import get_filename, get_path
from ..progress_bar import progress_bar_manager as pbm
from ..tracker import get_tracker
from ..utils import (
    check_blacklisted_tags_manga,
    create_directory,
    get_cover_art_url,
)

_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"

# Only formats that write one output per chapter. The "-volume" and "-single"
# formats merge chapters, which does not mix well with picking a few of them.
_FORMATS = {"cbz": None, "raw": None, "pdf": "PIL", "epub": "lxml", "cb7": "py7zr"}


class Cancelled(Exception):
    pass


# The file name template as the user configured it, before the GUI changes it
_user_template = _conf.default_conf["filename_chapter"]


def init():
    """Keep settings in memory (never rewrite the user's config file)
    and turn off the terminal progress bars."""
    global _user_template
    _user_template = config.filename_chapter
    _conf.no_read = True
    pbm.disabled = True


def available_formats():
    return [
        name
        for name, module in _FORMATS.items()
        if module is None or importlib.util.find_spec(module)
    ]


def languages():
    """Return ``{display name: language code}``"""
    return {
        i.name: i.value for i in Language if i not in (Language.All, Language.Other)
    }


def parse_manga_id(text):
    """Return the manga id if ``text`` is a MangaDex title URL or a bare id"""
    match = re.fullmatch(
        rf"(?:(?:https?://)?(?:www\.)?mangadex\.org/(?:title|manga)/)?({_UUID})(?:[/?#].*)?",
        text.strip(),
        re.IGNORECASE,
    )
    return match.group(1).lower() if match else None


def search(text, include_pornographic=False, limit=50):
    manga_id = parse_manga_id(text)
    if manga_id:
        return [Manga(_id=manga_id)]

    ratings = [
        i.value
        for i in ContentRating
        if include_pornographic or i != ContentRating.Pornographic
    ]
    return list(
        itertools.islice(IteratorManga(text.strip(), content_rating=ratings), limit)
    )


def _allowed(chapter):
    if chapter.pages == 0:  # external chapters have nothing to download
        return False
    if any(group.id in env.group_blacklist for group in chapter.groups):
        return False
    return not (chapter.user and chapter.user.id in env.user_blacklist)


def list_chapters(manga_id, language):
    """All downloadable chapters, including every group's version"""
    config.language = language
    chapters = map(Chapter.from_data, iter_chapters_feed(manga_id, language))
    return [c for c in chapters if _allowed(c)]


def group_names(chapter):
    """Names of the groups behind a chapter (or the uploader, if there is none)"""
    return [g.name for g in chapter.groups] or [chapter.groups_name]


def pick_preferred(chapters, group):
    """Ids of one upload per chapter, from ``group`` where it has one.

    Volumes are compared too, since some manga restart numbering each volume,
    but an upload without a volume matches that chapter number in any volume.
    """
    picked = []  # (chapter number, volume, id)

    def covered(chapter):
        return chapter.chapter is not None and any(
            number == chapter.chapter
            and (volume == chapter.volume or None in (volume, chapter.volume))
            for number, volume, _ in picked
        )

    # sorted() is stable: the preferred group goes first, the rest keep their order
    for chapter in sorted(chapters, key=lambda c: group not in group_names(c)):
        if not covered(chapter):
            picked.append((chapter.chapter, chapter.volume, chapter.id))

    return [chapter_id for _, _, chapter_id in picked]


def file_name_template(group_last):
    """The name always includes the group: without it, two groups' versions of
    one chapter would overwrite or hide each other. A custom setting is kept."""
    if _user_template != _conf.default_conf["filename_chapter"]:
        return _user_template
    if group_last:
        return "{chapter.simple_name} [{chapter.groups_name}]{file_ext}"
    return "[{chapter.groups_name}] {chapter.simple_name}{file_ext}"


def _without_volume(chapter):
    if chapter.volume is None:
        return chapter.simple_name
    return chapter.simple_name.replace(f"Vol. {chapter.volume} ", "", 1)


def remove_volumes(chapters):
    """Drop "Vol. N" from chapter names, except where a group has the same chapter
    number in more than one volume. Pass every chapter of the manga, so that a
    name does not depend on which chapters happen to be ticked."""
    volumes = {}
    for c in chapters:
        volumes.setdefault((c.groups_name, _without_volume(c)), set()).add(c.volume)

    for c in chapters:
        short = _without_volume(c)
        if len(volumes[(c.groups_name, short)]) == 1:
            c._simpl_name = short


def _watched_format(fmt_class, cancel, on_page):
    """Subclass a format so we can report page progress and stop between pages"""

    class Watched(fmt_class):
        def get_images(self, chap_class, images, path, count):
            original_iter = images.iter

            def watched_iter(log_info=False):
                for item in original_iter(log_info):
                    if log_info:
                        if cancel.is_set():
                            raise Cancelled()
                        on_page(item[0], chap_class.pages)
                    yield item

            images.iter = watched_iter
            return super().get_images(chap_class, images, path, count)

    return Watched


def download(
    manga_id,
    language,
    chapter_ids,
    folder,
    save_as,
    data_saver,
    cancel,
    on_chapter,
    on_page,
    group_last=False,
    hide_volume=False,
):
    """Download the selected chapters one at a time.

    ``on_chapter(chapter_id, status, done, total)`` is called as each one moves on.
    Return ``(number_ok, number_failed, output_path)``.
    """
    config.language = language
    config.save_as = save_as
    config.use_compressed_image = data_saver
    # "--path" is a str.format() template, so braces in the folder must be escaped
    escaped = os.path.abspath(folder).replace("{", "{{").replace("}", "}}")
    # Packed formats delete their temporary image folder, which has the same name
    # as a "raw" chapter folder. Keep raw downloads apart so they survive that.
    folder_name = "{manga.title} (images)" if save_as == "raw" else "{manga.title}"
    config.path = os.path.join(escaped, folder_name)

    config.filename_chapter = file_name_template(group_last)

    manga = Manga(_id=manga_id)
    blacklisted, tags = check_blacklisted_tags_manga(manga)
    if blacklisted:
        raise RuntimeError(f"This manga has blacklisted tags: {tags}")

    manga.fetch_chapters(language, all_chapters=True)
    if hide_volume:
        remove_volumes(manga.chapters.chapters)
    wanted = set(chapter_ids)
    selected = [c for c in manga.chapters.chapters if c.id in wanted]

    path = create_directory("", get_path(manga))

    cover_url = get_cover_art_url(manga.id, manga.cover, config.cover)
    if config.cover != "none" and cover_url:
        cover = FileDownloader(cover_url, path / "cover.jpg")
        cover.download()
        cover.cleanup()

    manga.tracker = get_tracker(save_as, path)
    fmt_class = _watched_format(get_format(save_as), cancel, on_page)

    ok = 0
    failed = len(wanted) - len(selected)  # removed from MangaDex since listing
    names = set()
    total = len(selected)

    for number, chapter in enumerate(selected, start=1):
        if cancel.is_set():
            raise Cancelled()

        # Two uploads can map to one file name. The second would be silently
        # treated as already downloaded, so say so instead.
        name = get_filename(manga, chapter, "", format="chapter")
        if name in names:
            failed += 1
            on_chapter(chapter.id, "Skipped: same file name", number, total)
            continue
        names.add(name)

        on_chapter(chapter.id, "Downloading", number - 1, total)
        manga.chapters.chapters = [chapter]
        try:
            # "all" stops the downloader from dropping duplicate chapter numbers
            fmt_class(path, manga, False, {"groups": ["all"]}).main()
        except Cancelled:
            on_chapter(chapter.id, "Stopped", number - 1, total)
            raise
        except Exception as e:
            failed += 1
            pbm.logger.error(f"{chapter.name}: {e}")
            on_chapter(chapter.id, "Failed", number, total)
        else:
            ok += 1
            on_chapter(chapter.id, "Done", number, total)

    return ok, failed, path.resolve()
