# Задание 1. Загрузка данных

Ты пишешь первый модуль генератора колод MTG: загрузку карт Pauper, ролей и известных комбо. Общая архитектура лежит в `ARCHITECTURE.md`, она заморожена. Этот файл важнее, если они расходятся.

**Готово, когда** `python -m pytest` проходит полностью, а команды из раздела «Команды» работают на настоящих данных.

## Правила

- Не меняй `tests/`. Если тест кажется ошибочным, напиши почему в `NOTES.md` и оставь его красным.
- Не подгоняй код под тесты: проверяющий запустит и другие, которых здесь нет. Всё, что они проверяют, описано ниже.
- Не делай того, чего здесь нет: вероятностей, подбора, LLM, базы данных, веб-интерфейса.
- Python 3.11+. Из библиотек только `ijson` и `pytest`, остальное из стандартной поставки.
- Если настоящие данные отличаются от описания, не угадывай. Останови сборку с понятной ошибкой и запиши отличие в `NOTES.md`.

## Файлы

```
deckgen/cards.py      normalize_card(raw: dict) -> dict
deckgen/roles.py      rule_roles(card: dict) -> set[str], работа с тегами
deckgen/build.py      build(raw_dir, out_dir, roles_path) -> dict (это же report.json)
deckgen/snapshot.py   load_snapshot(out_dir) -> Snapshot
deckgen/download.py   download(raw_dir, fetch=...) -> None
deckgen/__main__.py   команды
config/roles.toml     уже готов, код его только читает
```

## Команды

```
python -m deckgen download --raw data/raw
python -m deckgen build --raw data/raw --out data/snapshot
python -m deckgen tags --raw data/raw untap
```

Третья ищет подстроку в `slug`, `label` и `aliases` тегов. Она печатает slug, label и число карт Pauper с учётом дочерних тегов, от большего к меньшему. По её выводу будут исправлены имена в `roles.toml`.

## 1. Скачивание

1. Запросить `https://api.scryfall.com/bulk-data`. В `data[]` найти записи с `type` равным `oracle_cards` и `oracle_tags`, взять `jsonl_download_uri` и `updated_at`. Ссылки содержат дату, поэтому в код их не вписывать. Нет нужной записи: `ValueError` с её именем.
2. Скачать оба файла и `https://json.commanderspellbook.com/variants.json.gz`.
3. Сохранить как `oracle_cards.jsonl.gz`, `oracle_tags.jsonl.gz`, `variants.json.gz`, байты не менять.
4. Последним записать `sources.json`: для каждого файла `url`, `updated_at` (у комбо `null`) и `sha256`. Старый `sources.json` удалить до начала. Его наличие означает, что загрузка закончена.

`fetch(url) -> bytes` подменяется в тестах. Настоящая версия шлёт заголовки `User-Agent: deckgen/0.1` и `Accept: application/json;q=0.9,*/*;q=0.8`: без них Scryfall отвечает ошибкой.

## 2. Формат источников

**Карты и теги:** gzip, по одному JSON-объекту на строку. Тело может прийти и без gzip, поэтому смотри на первые два байта (`1f 8b`), а не на имя файла. То же для комбо.

**Карта:** `oracle_id`, `name`, `layout`, `mana_cost`, `cmc`, `type_line`, `oracle_text`, `colors`, `color_identity`, `keywords`, `produced_mana`, `legalities.pauper` (`legal`, `not_legal`, `banned`, `restricted`), `card_faces`. У двусторонних карт `mana_cost`, `oracle_text` и `colors` есть только внутри `card_faces`. У `layout: reversible_card` нет общего `oracle_id`, он лежит на сторонах; `type_line` и `cmc` тоже могут быть только там.

**Тег:** `id`, `slug`, `label`, `aliases`, `parent_ids`, `child_ids`, `taggings[]` с полями `oracle_id` и `weight` (`weak`, `median`, `strong`, `very_strong`). Любой из списков может быть `null`, как и `oracle_id` внутри `taggings`.

**Комбо:** один объект `{timestamp, version, variants: [...], aliases: [...]}`. Пример элемента `variants` есть в `tests/conftest.py`, функция `variant`. Файл содержит больше ста тысяч комбо, поэтому читай его потоком через `ijson.items(f, "variants.item", use_float=True)`. Память всей сборки не выше 500 МБ на 120 тысячах комбо.

## 3. Карты

В пул идут только карты с `legalities.pauper == "legal"`. Если один `oracle_id` встретился дважды, обычная карта важнее `reversible_card`.

`normalize_card` возвращает:

| Поле | Значение |
| --- | --- |
| `oracle_id`, `name`, `layout`, `color_identity` | как в источнике |
| `faces` | всегда список, минимум одна сторона: `name`, `mana_cost`, `type_line`, `oracle_text` |
| `mana_cost` | у передней стороны |
| `mana_value` | `cmc` целым числом |
| `colors` | верхнее поле, а если его нет, цвета передней стороны |
| `supertypes`, `types`, `subtypes` | разбор `type_line` передней стороны, разделитель ` — ` |
| `keywords` | отсортированы |
| `all_creature_types` | `true`, если есть ключевое слово Changeling |
| `is_land` | передняя сторона земля |
| `produced_mana` | как в источнике, без поля `[]` |
| `enters_tapped` | для земли `always`, `conditional` или `never`, для остальных `null` |
| `max_copies` | 4; `null` для базовых земель и «any number of cards named»; число для «up to seven cards named» |

`conditional` значит, что в предложении про вход повёрнутой есть `unless` или `if`. Нет обязательного поля: `ValueError` с именем поля и карты.

## 4. Роли

Роли и их теги перечислены в `config/roles.toml`.

**Теги.** Роль получает карта, на которой висит любой тег из `include` или любой его потомок. Родительские теги часто пусты, карты висят на дочерних.

- Связь засчитывается, если указана хотя бы с одной стороны: в `parent_ids` или в `child_ids`.
- Ветки из `exclude` вырезаются целиком, вместе с потомками, даже если к потомку есть другой путь. Вырезаются теги, а не карты: карта с тегами `tutor-land` и `tutor-creature` остаётся тютором.
- Имя ищется среди `slug`, затем среди `aliases`. Неизвестное имя идёт в отчёт, сборка продолжается.
- Циклы и ссылки на несуществующие теги ничего не ломают.

**Правила по тексту.** `rule_roles` смотрит на все стороны карты. До поиска убери текст в скобках: там напоминания, а не способности. Имя карты в тексте значит то же, что «this creature».

| Роль | Когда ставится | Когда нет |
| --- | --- | --- |
| `mana_creature` | существо, не земля, способность с `{T}` в стоимости даёт ману | мана только за жертву |
| `mana_rock` | то же для артефакта, который не существо | |
| `ramp` | ищет в библиотеке землю и кладёт на поле битвы | земля идёт в руку |
| `tutor` | ищет в библиотеке не землю, либо есть ключевое слово Transmute | ищет только землю, в том числе по имени типа: «a Forest card», «a Plains or Island card» |
| `selection` | смотрит или открывает две и более верхних карт своей библиотеки; scry; surveil | смотрит одну карту |
| `draw` | ты берёшь карты | «whenever you draw a card», берёт соперник |
| `removal` | уничтожает или изгоняет чужой перманент, наносит урон существу или любой цели, даёт существу −X/−X | цель «you control», карта в кладбище |
| `counterspell` | «counter target … spell» или «ability» | |
| `protection` | даёт твоему существу или перманенту hexproof, shroud, indestructible, protection from | |
| `sacrifice_outlet` | в стоимости способности жертва другого существа, перманента или артефакта | жертвует только себя; срабатывает на чужую жертву |
| `recursion` | возвращает карту из твоего кладбища в руку или на поле | возвращает изгнанную карту |
| `untap` | разворачивает себя, цель или группу | «doesn't untap» |

**Соединение.** Роли от тегов ставятся всегда. Правило с `rule = "always"` добавляет роль любой карте. Правило `"fallback"` работает, только если теги не дали карте ни одной роли.

Запись роли: `{"role", "source": "tag" | "rule", "weight", "tags"}`. У тегов `weight` самый сильный из найденных, `tags` это отсортированные `slug`, на которых карта висит напрямую. У правил `weight` равен `null`, `tags` пуст. Роли отсортированы по имени. Незнакомый `weight` считается слабее всех и попадает в отчёт.

## 5. Комбо

Проверки идут по порядку, причина отказа одна, первая сработавшая:

1. `status`: статус не `OK`.
2. `not_pauper`: `legalities.pauper` ложно. Если самого ключа нет, это `ValueError`, а не отказ.
3. `commander_only`: у любого элемента `uses` или `requires` стоит `mustBeCommander`, либо его единственная зона `C`.
4. `card_not_in_pool`: карты из `uses` нет в нашем пуле по `oracleId`.

Поля записи: `id`, `cards` (`oracle_id`, `name`, `quantity`, `zones`), `templates` (`name`, `scryfall_query`, `quantity`, `zones`), `results`, `complete`, `identity`, `mana_needed`, `mana_value_needed`, `easy_prerequisites`, `notable_prerequisites`, `description`, `popularity`.

`templates` берутся из `requires`: это «любая карта такого вида», а не конкретная. `complete` истинно, только если шаблонов нет.

## 6. Результат сборки

- `cards.jsonl`, отсортирован по `oracle_id`; поле `roles` добавлено к карте.
- `combos.jsonl`, отсортирован по `id`.
- `manifest.json`: версия схемы (1), содержимое `sources.json`, sha256 файла ролей.
- `report.json` в таком виде:

```
cards:  input, pool, banned [имена]
roles:  by_tag                карт хотя бы с одной ролью от тега
        by_rule_only          карт, где все роли от правил
        nonland_without_role  не земель без ролей
        per_role              {роль: число карт}
        tag_vs_rule           {роль: {both, tag_only, rule_only}}
                              только по картам, у которых есть роль от тега
        unknown_slugs, unknown_weights
combos: input, kept, complete, cards_not_in_pool [имена]
        dropped {status, not_pauper, commander_only, card_not_in_pool}
```

- `report.md`: то же для человека, по-русски, с процентами.
- `review_sample.csv`: до 100 карт для ручной проверки. 50 с ролью от тега, 25 только от правил, 25 не земель без роли; если какой-то группы не хватает, просто меньше строк. Выбор случайный с постоянным сидом. Колонки: `name`, `type_line`, `text`, `roles`, `sources`, `верно`, `комментарий`; последние две пустые. Кодировка `utf-8-sig`, чтобы файл открывался в Excel.

Общие требования:

- Одинаковые входные файлы дают побайтно одинаковый результат на любой машине. Времени запуска в файлах нет. Порядок строк в источнике не важен.
- До начала сверяются `sha256` из `sources.json`. Не совпало или файла нет: `ValueError` с именем файла.
- Сборка идёт во временную папку и переименовывается в конце. После ошибки прежний снимок цел, а новой папки нет.

## 7. Чтение снимка

`load_snapshot(path)` даёт объект с полями `cards` (`oracle_id` → карта) и `combos` (список), а также методом `find_card(name)`. Поиск не зависит от регистра. Он находит карту по полному имени и по имени передней стороны, полное имя важнее. Не нашлось: `None`.

## Что сдать

Весь проект архивом или ссылкой на GitHub, вместе с `NOTES.md` и папкой `data/snapshot`. В `NOTES.md` напиши, что решил сам, где сомневался и чем настоящие данные отличались от описания.
