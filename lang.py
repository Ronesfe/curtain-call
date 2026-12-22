"""한국어와 영어. 글마다 둘을 나란히 적고 지금 언어의 것을 고른다. 언어는 극본의 "lang" 이 정한다.
Korean and English side by side. The play's "lang" decides which one is used."""
NOW = 'ko'      # 서버 알림의 언어. 판이 돌 때의 글은 그 판의 극본을 따른다


def t(ko, en, lang=None):
    return en if (lang or NOW) == 'en' else ko
