# カレンダー壁紙メーカー

[English](README_en.md) | 日本語

好きな画像(または標準の背景)を16:9のデスクトップ壁紙に加工し、日付やカレンダーを描画するGUIアプリです。

## 主な機能

- **2つのタブ**
  - **本日の表示**(既定): 年月・日付・曜日(英語3文字)・天気を左下に表示。毎日書き換える用途のため年月の指定欄はなく、黒帯もありません。
  - **カレンダー(年月指定)**: 年月を指定し、横一列/週ごとグリッドのカレンダーを描画。
- **天気の場所**: 一覧から選ぶか、世界中の地名を検索して候補から選択。「現在地(自動)」は Windows の位置情報を使い、使えないときは接続元のIPアドレスから推定します(ずれることがあります)。座標は約1km単位に丸めて送信。3時間おきに更新。
- **壁紙に設定**: ボタン1つで、今の表示を画像として保存してデスクトップ壁紙に設定(Windows / Mac / Linux)
- **タスクトレイ常駐**(`pystray` が必要): ウィンドウを閉じても常駐し、日付が変わると壁紙を自動更新
- **PC起動時に自動起動**(Windows / Linux): 起動時にトレイへ入り、今日の壁紙を設定
- **二重起動の防止**: 2つ目を起動すると、動いている方のウィンドウを開く
- **表示言語の切替**: 日本語 / English(画面下部の「言語」)
- 背景画像の選択、解像度(1280×720〜4K)、PNG/JPEG、フォント、文字サイズ、黒縁取り

## 必要環境

- Python 3.10以降、Pillow、Tkinter(Linuxは `sudo apt install python3-tk`)
- トレイ常駐を使う場合は `pystray`

```bash
pip3 install -r requirements.txt
```

## 実行方法

```bash
python3 app.py            # GUI
python3 app.py --tray     # ウィンドウを出さずトレイへ(自動起動用)
python3 cli.py --help     # GUIなしで壁紙を生成
python3 daily_wallpaper.py   # 今日の壁紙を生成して適用(cron / タスクスケジューラ用)
```

### Windows でダブルクリック起動

1. `create_shortcut.bat` を1回ダブルクリック(デスクトップとこのフォルダにアイコン付きショートカットを作成)
2. 以降はショートカットから起動(`launch_gui.vbs` 経由でコンソールは出ません)。起動に失敗したときは `launch_error.log` に原因が残ります。
3. アイコンは `python3 tools/make_icon.py .` で作り直せます。

### exe 化(任意・Windows)

`build_exe.bat` を実行すると `%LOCALAPPDATA%\CalendarWallpaperMaker\dist\CalendarWallpaperMaker\CalendarWallpaperMaker.exe` ができます(アイコン同梱)。その後 `create_shortcut.bat` を実行すると、ショートカットが exe を指します。自動起動の登録も exe を指すようになります(GUIのチェックを入れ直してください)。トレイのアプリ名も「CalendarWallpaperMaker」になります。

## ファイル構成

| ファイル | 役割 |
|---|---|
| app.py | GUI本体(タブ、プレビュー、保存、壁紙に設定、トレイ、言語切替) |
| i18n.py | 表示文字列(日本語/英語) |
| tray_support.py | トレイ・自動起動・二重起動防止・壁紙の適用(OS別) |
| calendar_renderer.py | 描画(本日の表示 / 横一列 / 週ごとグリッド) |
| weather.py | 天気取得(wttr.in / OpenWeatherMap) |
| cli.py / daily_wallpaper.py | GUIなしの生成 / 毎日の自動更新 |
| geolocation.py | 現在地(Windows)・地名検索([Open-Meteo](https://open-meteo.com/) / GeoNames) |
| image_processor.py, font_utils.py, constants.py | 画像加工・フォント一覧・定数 |
| launch_gui.vbs, create_shortcut.bat, tools/make_icon.py, assets/ | Windows起動用・アイコン |

## メモ

- 天気の取得に失敗したときは、天気なしで表示します。既定の場所は岡山です(`daily_wallpaper.py` は `WEATHER_LOCATION` で指定)。
- 記号(☁ ☂)はフォントによって無いため、記号だけ別フォントで描いています。
- トレイのアプリ名が「Python」と表示される場合があります(Python のまま動かしているため。exe 化すると直ります)。
- 詳細な仕様は `rules.md`、未解決事項は `open_issues.md` を参照。

## ライセンス

MIT([LICENSE](LICENSE) 参照)。
