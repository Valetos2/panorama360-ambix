# Panorama360

[Сайт проекта](https://valet2.com/panorama/) · [Открыть плеер](https://valet2.com/panorama/AmbiX.html) · [Проверить направление звука](https://valet2.com/panorama/AmbiX.html#test) · [Windows x64](https://valet2.com/panorama/Panorama360-1.2.1-win-x64.zip) · [Руководство](GUIDE.md)

**A local toolkit for 360° video and first-order AmbiX audio.** Play your own files in a browser, inspect the sound field and test five directions without a recording. The Windows application matches an external recorder to stitched footage, corrects drift, rotates and repairs the audio, and exports a spherical HEVC MP4, a four-channel WAV and an interactive HTML report. The interface and manual are in Russian.

## Прослушивание без установки

[Откройте плеер](https://valet2.com/panorama/AmbiX.html) в Chrome или Edge и перетащите на страницу своё видео 360°, четырёхканальный WAV AmbiX или оба файла сразу. Отдельный WAV должен быть уже синхронизирован с видео. Все файлы читаются локально. Плеер можно [скачать одним HTML-файлом](https://valet2.com/panorama/#player) для работы без сети.

Выберите стерео, бинауральный режим для наушников или 5.1 при наличии шести выходов. Для просмотра в окне 16:9 тяните изображение мышью. Клавиша Home возвращает исходное направление. Для знакомства со звуковым полем откройте [тест](https://valet2.com/panorama/AmbiX.html#test) и нажмите «Пуск». Браузер создаёт пять коротких импульсов шума в разных направлениях.

![Плеер и поле тестового звука](docs/player.png)

## Синхронизация и экспорт

1. Скачайте [архив для Windows 10/11 x64](https://valet2.com/panorama/Panorama360-1.2.1-win-x64.zip), проверьте [SHA-256](https://valet2.com/panorama/SHA256SUMS.txt) и распакуйте в новую папку. Нужен .NET Framework 4.8.
2. Запустите `Setup.exe`. Выберите процессор или вариант с NVIDIA. Установщик загрузит проверяемые по SHA-256 компоненты в локальную папку. Файлы из [списка загрузок](dependencies.txt) можно заранее положить в `downloads`. Сборка без цифровой подписи. Глобальная установка Python и изменение PATH не требуются.
3. Подготовьте в Insta360 Studio уже сшитый сферический MP4 2:1, HEVC hvc1, 8 бит, 4:2:0 BT.709, постоянная частота кадров, с метаданными 360° и звуком AmbiX 48 кГц. Для 8K выберите 7680 × 3840.
4. В `Panorama360.exe` укажите экспорт Studio, соответствующий INSV и при наличии WAV рекордера. Для AmbiX первого порядка нужен порядок W, Y, Z, X (ACN/SN3D). Для переноса ракурсов можно указать проект Studio. Выберите отдельную папку вывода.
5. Нажмите «Проверить», затем «Проба на 12 с». Сравните результат с камерой и рекордером в отчёте. После проверки выберите «Полный экспорт».

![Окно приложения для Windows](docs/windows.png)

Программа ищет совпадение по звуку, оценивает расхождение часов и ориентацию рекордера. Подозрительные низкочастотные участки можно фильтровать или плавно заменять звуком камеры. При отсутствии WAV программа использует звук камеры. Профиль коррекции получен на связке X5 и Zoom H3-VR. Проверьте незнакомое оборудование короткой пробой.

Экспорт включает `Panorama.mp4`, `AmbiX.wav`, `report.html` с прослушиванием и общий `Atlas360.html`. Видео кодируется заново. Сглаживание краёв выравнивает локальную яркость, геометрия склейки определяется в Studio. Отчёты и файлы проектов содержат локальные пути. Перед публикацией или отправкой отчётов проверьте их содержимое.

## Сборка из исходников

Выполняйте команды в корне репозитория. Для автономного плеера и HTML-руководства достаточно обычного Python 3.12–3.14 и стандартной библиотеки.

```sh
python -B build.py --player
```

Откройте `build/web/AmbiX.html`. Шаблон `player.html` в корне получает стили, код и фильтры во время сборки.

Для Windows нужны 64-битный Python, компилятор C# и WPF из .NET Framework 4.8, Visual Studio Build Tools с MSVC x64 и Windows SDK. Запустите из чистой копии репозитория.

```powershell
python -B build.py
.\build\Panorama360\Setup.exe --cpu
.\build\Panorama360\Panorama360.exe
```

Для сборки с ускорением установите CUDA Toolkit с NVRTC и переменной `CUDA_PATH`. Проверено с CUDA 13.5. В чистой копии выполните

```powershell
python -B build.py --gpu
.\build\Panorama360\Setup.exe --nvidia
.\build\Panorama360\Panorama360.exe
```

Готовое приложение находится в `build/Panorama360`, статический сайт и архив для распространения в `build/web`. Для смены варианта используйте новую папку сборки. Установщик не заменяет существующий каталог `engine`.

## Проверка

После установки компонентов тест создаст временные синтетические записи с известной задержкой, поворотом, гулом и перегрузом. Он проверит сопоставление, пространственный звук, выходные метаданные, отчёт и атлас. На совместимой NVIDIA замените `cpu` на `gpu` для проверки ускорения.

```powershell
.\build\Panorama360\engine\python.exe -B tests\roundtrip.py cpu
```

## Лицензия

Собственный код и документация распространяются по [MIT](LICENSE). Фильтры SADIE из Google Omnitone сохраняют [Apache 2.0](player/LICENSE-Omnitone.txt). См. [сторонние компоненты](THIRD-PARTY.txt).

Panorama360 — независимый проект. Для этой версии не требуется Insta360 SDK. Приложение не сшивает исходные кадры двух объективов. Studio и SDK распространяются правообладателем отдельно. Не добавляйте их архивы, бинарные файлы или пользовательские записи в репозиторий.
