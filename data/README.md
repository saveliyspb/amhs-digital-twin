# Исходные данные

Модель запускается и без этих файлов: подготовленные таблицы уже лежат в `model/`. Исходные наборы нужны, только если пересчитывать входные таблицы.

Скачайте два файла набора 4 (LVHM_E) и положите их в эту папку:

| Файл | Что в нем | Откуда |
|---|---|---|
| `SMT_2020_Model_Data_-_LVHM_E.xlsx` | маршруты, группы оборудования, план запуска партий | [SMT2020](https://p2schedgen.fernuni-hagen.de/index.php/downloads/simulation), папка `General Data/dataset 4` |
| `SMAT_2022_Model_Data_-_LVHM_E.xlsx` | сеть путей, порты, буферы, тележки OHT | [SMAT2022](https://github.com/kwoo-lee/SMAT2022), папка `General Data/dataset 4` |

Затем из корня репозитория:

```
python scripts/prepare_input.py "data/SMT_2020_Model_Data_-_LVHM_E.xlsx" "data/SMAT_2022_Model_Data_-_LVHM_E.xlsx" "model/входные_данные_LVHM_E.xlsx"
```

После этого таблицы нужно заново импортировать в базу данных модели в AnyLogic.
