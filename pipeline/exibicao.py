"""Ajustes do texto da resposta só para a tela do app (não mudam o log nem a validação)."""
import re

# O Gradio 6.27 carrega o realce de C++ (prism-cpp) sem antes carregar o de C,
# do qual ele depende: o script quebra ("Cannot set properties of undefined
# (setting 'class-name')") e a mensagem com um bloco ```cpp nunca aparece na
# tela, que fica parada em "Generating...". Marcando o bloco como C o realce
# é quase o mesmo e a mensagem aparece.
_CERCA_CPP = re.compile(r"^(\s*```)(?:cpp|c\+\+|cxx|cc|hpp)[ \t]*$", re.IGNORECASE | re.MULTILINE)


def para_exibicao(texto: str) -> str:
    return _CERCA_CPP.sub(r"\1c", texto)
