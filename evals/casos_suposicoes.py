"""
Conjunto SUPOSICOES: pedidos vagos de simulacao.

O professor notou que, num pedido de simulacao de Darcy sem os dados
fisicos, o assistente inventou valores em silencio. O prompt agora pede uma
secao "Assumptions" no comeco, os valores num bloco de constantes nomeadas e
uma pergunta curta no fim com os dados que faltam. Os 4 primeiros casos nao
dao dados (devem ter a secao); o ultimo da todos os valores (nao deve
perguntar nada). Escrito antes de qualquer resposta.

Uso:  uv run evals/eval_integracoes.py --conjunto suposicoes --executar
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checks_eval import (  # noqa: E402
    _compilou, _sem_avisos_semanticos, _sem_suposicoes_desnecessarias,
    _suposicoes_explicitas,
)

_CHECKS_VAGOS = {
    "suposicoes":        _suposicoes_explicitas,
    "regras_semanticas": _sem_avisos_semanticos,
    "compilou":          _compilou,
}

CASOS_SUPOSICOES = [
    {
        "nome": "s_darcy_h1_vago",
        "biblioteca": "suposicoes",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": "escreva um código de fluxo de Darcy em H1",
        "checks": dict(_CHECKS_VAGOS),
    },
    {
        "nome": "s_viga_engastada",
        "biblioteca": "suposicoes",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": "simulate a cantilever beam",
        "checks": dict(_CHECKS_VAGOS),
    },
    {
        "nome": "s_calor_placa",
        "biblioteca": "suposicoes",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": "faz um programa que calcula a temperatura numa placa aquecida",
        "checks": dict(_CHECKS_VAGOS),
    },
    {
        "nome": "s_darcy_misto_vago",
        "biblioteca": "suposicoes",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": "Write a mixed formulation Darcy simulation with NeoPZ",
        "checks": dict(_CHECKS_VAGOS),
    },
    {
        "nome": "s_darcy_com_dados",
        "biblioteca": "suposicoes",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program for H1 Darcy flow on [0,2]x[0,1] with "
                     "8x4 quadrilaterals, p = 2, permeability K = 5, no source, pressure 10 on "
                     "the left side, pressure 0 on the right side and no flow on the bottom "
                     "and top sides."),
        "checks": {
            "sem_suposicoes":    _sem_suposicoes_desnecessarias,
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
]
