{# Where a DuckDB function and the old engine's function of the same name differ. #}

{# Python strips every blank character, DuckDB's trim only the wide spaces. In this pattern \s is
   the ordinary blanks, \p{Z} the wide ones, and the rest are control characters. #}
{% macro python_blanks() %}[\s\x0b\x1c-\x1f\x85\p{Z}]+{% endmacro %}

{% macro python_rstrip(text) %}regexp_replace({{ text }}, '{{ python_blanks() }}$', ''){% endmacro %}

{% macro python_strip(text) %}regexp_replace({{ text }}, '^{{ python_blanks() }}|{{ python_blanks() }}$', '', 'g'){% endmacro %}

{# The capital of the German letter ß: Postgres keeps ß, DuckDB makes it ẞ. #}
{% macro postgres_upper(text) %}translate(upper({{ text }}), 'ẞ', 'ß'){% endmacro %}

{# DuckDB knows a newer Unicode version than Python 3.12: it has capitals for 75 rare letters that
   Python leaves alone (phonetic signs and historic scripts). This turns them back. Without it, only
   text with one of these letters differs. #}
{% macro python_upper(text) %}translate(upper({{ text }}),
    'ƛɤɷɼᲊꟍ꟏ꟓꟕꟛꭋꭌ𐵰𐵱𐵲𐵳𐵴𐵵𐵶𐵷𐵸𐵹𐵺𐵻𐵼𐵽𐵾𐵿𐶀𐶁𐶂𐶃𐶄𐶅𖺻𖺼𖺽𖺾𖺿𖻀𖻁𖻂𖻃𖻄𖻅𖻆𖻇𖻈𖻉𖻊𖻋𖻌𖻍𖻎𖻏𖻐𖻑𖻒𖻓𝽁𝽉𝽋𝽎𝽒𝽩𝽫𝽭𝽯𝽳𝽵𝽷𝽹𝽻𝽽𝽿',
    'ꟜꟋ꟝꟢ᲉꟌ꟎꟒꟔Ꟛ꭬꭭𐵐𐵑𐵒𐵓𐵔𐵕𐵖𐵗𐵘𐵙𐵚𐵛𐵜𐵝𐵞𐵟𐵠𐵡𐵢𐵣𐵤𐵥𖺠𖺡𖺢𖺣𖺤𖺥𖺦𖺧𖺨𖺩𖺪𖺫𖺬𖺭𖺮𖺯𖺰𖺱𖺲𖺳𖺴𖺵𖺶𖺷𖺸𝽀𝽈𝽊𝽍𝽑𝽨𝽪𝽬𝽮𝽲𝽴𝽶𝽸𝽺𝽼𝽾'){% endmacro %}
