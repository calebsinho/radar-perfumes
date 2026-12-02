from scraper.normalizar import clave


def test_mismo_perfume_distinto_nombre_y_marca():
    # Juleriaque repite la línea ("Red Wood Red Wood") y escribe la marca "DSQUARED"; Beauty24 dice "Pour Femme" y "Dsquared2"
    a = clave("Red Wood Red Wood EDT 50 ml", "DSQUARED")
    b = clave("Red Wood Pour Femme EDT 50 ml", "Dsquared2")
    assert a == b == "dsquared|red wood|edt|50"


def test_no_rompe_claves_normales():
    assert clave("Perfume Hombre 1 Million EDT x 100 ml - Paco Rabanne", "Paco Rabanne") == "paco rabanne|1 million|edt|100"
    assert clave("Good Girl EDP 80 ml", "Carolina Herrera") == "carolina herrera|good girl|edp|80"
