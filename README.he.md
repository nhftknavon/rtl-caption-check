# בדיקת כתוביות בעברית

`rtl-caption-check` הוא כלי מקומי לבדיקת קובצי כתוביות SRT לפני ייצוא.
הוא מתאים לעברית, לאנגלית ולשילוב ביניהן. הקוד אינו שולח את הכתוביות
לשרת ואינו דורש מפתח API.

## התחלה מהירה

נדרשת Python בגרסה 3.9 ומעלה. מתוך תיקיית הפרויקט:

```sh
PYTHONPATH=src python3 -m rtl_caption_check check examples/hebrew-english.srt
PYTHONPATH=src python3 -m rtl_caption_check check examples/overlap.srt --json
```

הבדיקה מדווחת על מבנה שבור, זמנים לא תקינים, חפיפות, מספרי כתוביות
כפולים, שורות ארוכות ותווי Unicode שעלולים להשפיע על הכיווניות.
ברירת המחדל לאורך שורה היא 42 תווי Unicode, ואפשר לשנות אותה.

לנרמול סיומות שורה וייצוג Unicode לקובץ חדש:

```sh
PYTHONPATH=src python3 -m rtl_caption_check normalize input.srt --output normalized.srt
```

הכלי מסרב לדרוס קובץ קיים. הוא משמר את סדר הדיאלוג ואת הזמנים.
הדגל האופציונלי `--strip-bidi-controls` מסיר רק תווי embedding/override
בטווח `U+202A` עד `U+202E`; הוא עשוי לשנות את התצוגה ולכן דורש צפייה
ובדיקה בנגן שבו משתמשים. סימני LRM/RLM ותווי isolate נשמרים.

הכלי אינו שומע את ההקלטה או צופה בסרטון. הוא אינו יכול לוודא שכל
המילים שנאמרו מופיעות בכתוביות, או שהתזמון תואם לדיבור.

זו גרסת אלפא ראשונית, עם דוגמאות מומצאות וללא תלויות בזמן הריצה.
להתקנה, פורמט דוחות, מגבלות, בדיקות ותרומה לפרויקט —
ראו [README.md](README.md) ו־[CONTRIBUTING.md](CONTRIBUTING.md).

רישיון: [MIT](LICENSE).
