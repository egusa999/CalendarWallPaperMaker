"""画像を16:9のキャンバスへクロップ&リサイズする処理を担当するモジュール。"""

import logging
from pathlib import Path

from PIL import Image

from constants import OUTPUT_WIDTH, OUTPUT_HEIGHT

logger = logging.getLogger(__name__)


class ImageLoadError(Exception):
    """画像の読み込みに失敗したことを表す例外。"""


def load_image(image_path: str) -> Image.Image:
    """指定パスの画像を読み込み、RGBモードで返す。

    外部入力(ユーザーが選択したファイルパス)を扱うため、
    存在確認と読み込み失敗を明示的に検証する。
    """
    path = Path(image_path)
    if not path.is_file():
        raise ImageLoadError(f"画像ファイルが見つかりません: {image_path}")

    try:
        image = Image.open(path)
        image.load()
    except Exception as exc:
        logger.exception("画像の読み込みに失敗しました: %s", image_path)
        raise ImageLoadError(f"画像を開けませんでした: {image_path}") from exc

    return image.convert("RGB")


def fit_to_16_9(
    image: Image.Image,
    target_width: int = OUTPUT_WIDTH,
    target_height: int = OUTPUT_HEIGHT,
) -> Image.Image:
    """画像を中央基準でクロップし、16:9・指定解像度のキャンバスへリサイズする(カバーフィット)。"""
    target_ratio = target_width / target_height
    src_width, src_height = image.size
    src_ratio = src_width / src_height

    if src_ratio > target_ratio:
        # 元画像が横長すぎる → 左右をクロップ
        new_width = int(src_height * target_ratio)
        offset = (src_width - new_width) // 2
        box = (offset, 0, offset + new_width, src_height)
    else:
        # 元画像が縦長すぎる → 上下をクロップ
        new_height = int(src_width / target_ratio)
        offset = (src_height - new_height) // 2
        box = (0, offset, src_width, offset + new_height)

    cropped = image.crop(box)
    return cropped.resize((target_width, target_height), Image.LANCZOS)
