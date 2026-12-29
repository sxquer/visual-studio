# Сборка пробы 8.2

Это исходники конкретной постановки. Универсальные инструкции для других сюжетов лежат [в протоколе](../../../docs/anchors.md). Нужны macOS с Metal, системные шрифты, Command Line Tools, FFmpeg с libx264, ffprobe, Python 3.12 и uv.

## Сырьё

Укажите в `ARCHIVE_DIR` абсолютный путь к локальной папке с разрешёнными для пробы изображениями из [досье](../evidence.json). В репозиторий они не включены. Точные контрольные суммы приведены в [archive.sha256](archive.sha256). Обрезка и разрешение важны для привязки указателей. При изменении источника перепроверьте координаты и статус использования.

| Файлы | Публикация |
|---|---|
| contract.jpg | E09 · договор Скотта и Кёнига |
| patent.jpg | E11 · патентный рисунок INPI |
| label.jpg, traces.jpg | E12 · репродукция листа № 5 и увеличенный фрагмент |
| portrait.jpg, title.jpg | E10 · Лоран с семейным экземпляром и его титульный лист |

## Воспроизведение

Рабочая папка — `examples/znakomy-golos-2/reel`. Сначала проверьте шесть входов. Для локальной озвучки `setup.sh` загружает зависимости и модель Silero. В закрытом окружении подготовьте их заранее. Промежуточные файлы остаются на диске.

```sh
set -eu
: "${ARCHIVE_DIR:?Укажите абсолютный путь к архиву}"
list="$PWD/archive.sha256"
(cd "$ARCHIVE_DIR" && shasum -a 256 -c "$list")
sh voice/setup.sh
voice/.venv/bin/python voice/make.py
voice/.venv/bin/python voice/checked.py
voice/.venv/bin/python voice/audit.py
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python numpy pillow opencv-python-headless
.venv/bin/python render.py stills
python3 drum/render.py --parts ../voice/parts.json
bash drum/verify.sh
bash sheet/build.sh
python3 sheet/render.py --onset 0.925 --samples 6 --scale 1.42
bash sheet/check.sh
.venv/bin/python render.py all assemble manifest
```

`stills` создаёт пробы двухмерных сцен. Команда `render.py A8 assemble manifest` позволяет изменить один фрагмент, если остальные клипы уже собраны и границы речи не менялись. В `notes.json` лежат редакторские решения. В `scenes.py` — документы, графика и чтение светлых линий. Координаты и движение опираются на пиксели репродукции. В [drum](drum/) и [sheet](sheet/) — две постановки с трёхмерной геометрией. Их можно проверять отдельно.

Число 0,925 — измеренное смещение слова «ещё» в этой озвучке. После замены голоса прослушайте стыки, проверьте опорные слова и скорректируйте смещения. Даже при тех же настройках разные версии синтезатора и кодировщика могут дать другой хронометраж или контрольную сумму. Не переносите отметку приёмки с предыдущей копии.

## Локальный просмотр новой сборки

Чтобы оставить исходный журнал проекта целым, из папки `reel` скопируйте файлы в отдельный рабочий каталог. Перед приёмкой посмотрите ролик с голосом и без него.

```sh
case_dir=$(mktemp -d)
cp ../{story,evidence,resonance,derivatives,stages}.json anchors.mp4 anchors.json "$case_dir/"
python3 ../../../tools/visual.py check "$case_dir" 2.3
python3 ../../../tools/anchor_player.py "$case_dir" --poster A4
printf '%s\n' "$case_dir/watch.html"
```

Плееру в дальнейшем нужны только `watch.html` и `anchors.mp4` рядом друг с другом. Оба файла содержат материалы для внутреннего просмотра.
