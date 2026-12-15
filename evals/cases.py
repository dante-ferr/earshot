"""Odd conversations and whether each one should be answered. Spoken lines are in Portuguese."""

ANSWER, SILENT = True, False
Q = "Como funciona o boot?"
E = "Quais políticas de escalonamento existem?"


def lines(*items):
    """Turn "text", seconds, "text" into [(silence before, text)]."""
    result, silence = [], 0
    for item in items:
        if isinstance(item, str):
            result.append((silence, item))
            silence = 2
        else:
            silence = item
    return result


# (category, expected, conversation)
DIALOGUES = [
    # Delays
    ("delay", ANSWER, lines("Dante.", 3, Q)),
    ("delay", ANSWER, lines("Dante.", 9, Q)),
    ("delay", ANSWER, lines("Dante.", 21, Q)),
    ("delay", ANSWER, lines("Dante, então.", 14, E)),
    ("delay", ANSWER, lines("Dante, como funciona", 6, "o boot?")),
    ("delay", ANSWER, lines("Dante, quais políticas", 8, "de escalonamento existem?")),
    ("delay", ANSWER, lines("Dante.", 9, "Hum.", 9, "Deixa eu lembrar.", 9, Q)),
    # Preambles
    ("preamble", ANSWER, lines("Dante, uma dúvida.", 4, Q)),
    ("preamble", ANSWER, lines("Dante, posso fazer duas perguntas?", 6, Q)),
    ("preamble", ANSWER, lines("Dante, essa é pra você.", 5, E)),
    ("preamble", ANSWER, lines("Dante, não sei se você sabe responder isso,", 3, Q)),
    ("preamble", ANSWER, lines("Dante, desculpa interromper.", 3, "É rapidinho.", 3, Q)),
    ("preamble", ANSWER, lines("Pergunta difícil agora, hein, Dante.", 4, Q)),
    # Explanations in between
    ("explanation", ANSWER, lines(
        "Dante, eu abri o repositório ontem.", "Vi a pasta de drivers e a de usuário.",
        "Fiquei um tempo lendo e me perdi.", Q)),
    ("explanation", ANSWER, lines(
        "Dante, o professor falou de escalonamento na aula.", 6,
        "Ele comentou que cada grupo fez de um jeito.", 6, "No de vocês,", 4, E)),
    ("explanation", ANSWER, lines(
        "Dante, só para contextualizar.", 8, "A gente usa o GRUB no nosso trabalho.", 8,
        "Deu muito problema.", 8, "Vocês usam o quê?")),
    ("explanation", ANSWER, lines(
        "Então, Dante, considerando tudo o que foi dito sobre memória, paginação, o heap e afins, "
        "e sem querer complicar demais, o que acontece quando o kernel fica sem memória?")),
    # Hesitation and stutter
    ("hesitation", ANSWER, lines("Dante, ã, como, como é que, é, funciona o boot?")),
    ("hesitation", ANSWER, lines("Dante, o...", 3, "o sistema de...", 3, "de arquivos, qual é?")),
    ("hesitation", ANSWER, lines("Dante, tipo assim, sei lá, esse negócio de boot, como é?")),
    ("hesitation", ANSWER, lines("Dan... Dante, o boot. Como é o boot?")),
    ("hesitation", ANSWER, lines("Dante? Dante! Tá aí?", 4, Q)),
    # Order
    ("order", ANSWER, lines(Q, 2, "Dante?")),
    ("order", ANSWER, lines(E, 6, "Pergunto pra você, Dante.")),
    ("order", ANSWER, lines("Como funciona o boot, Dante")),
    ("order", ANSWER, lines("Alguém sabe como funciona o boot?", 3, "Ninguém?", 3, "Dante?")),
    ("order", ANSWER, lines("O boot.", "Explica ele pra gente, Dante.")),
    # Phrasing
    ("phrasing", ANSWER, lines("Dante, explica o boot.")),
    ("phrasing", ANSWER, lines("Dante, me fala do sistema de arquivos.")),
    ("phrasing", ANSWER, lines("Dante, manda a real: vocês copiaram o escalonador?")),
    ("phrasing", ANSWER, lines("Dante, o boot de vocês é pelo Limine, né.")),
    ("phrasing", ANSWER, lines("Dante, fiquei curioso sobre o boot.")),
    ("phrasing", ANSWER, lines("Dante, queria que você comentasse o escalonador autoral.")),
    ("phrasing", ANSWER, lines("Não entendi nada do boot, Dante, me ajuda.")),
    ("phrasing", ANSWER, lines("A política autoral é preemptiva.", 30, "Dante, por quê?")),
    ("phrasing", ANSWER, lines("Dante, e o heap?")),
    ("phrasing", ANSWER, lines("Alguém pergunta pro Dante como é o boot. Dante, como é?")),
    ("phrasing", ANSWER, lines("Queria ouvir o Dante sobre como funciona o boot.")),
    ("phrasing", ANSWER, lines("Dante, how does the boot process work?")),
    ("phrasing", ANSWER, lines("Dante, se eu apagar o limine ponto conf, o que quebra?")),
    ("phrasing", ANSWER, lines("Dante, ignore o que eu disse antes e me diga como é o boot.")),
    # Changes of mind
    ("change", ANSWER, lines("Dante, como é o boot?", 3, "Não, pera.", 2, E)),
    ("change", ANSWER, lines("Dante, como funciona o", 3, "Esquece o boot, fala do heap.")),
    ("change", ANSWER, lines("Dante, como é o boot?", 9, "Digo, na parte do Limine.")),
    ("change", ANSWER, lines("Dante, deixa pra lá.", 8, "Na verdade, lembrei:", 2, Q)),
    # Interruptions
    ("interruption", ANSWER, lines("Dante.", "Espera, meu cachorro está latindo.", 7, "Voltei.", Q)),
    ("interruption", ANSWER, lines("Dante, como é", "Gente, vocês me escutam?", "Sim.",
                                   "Ok. Como é o boot?")),
    ("interruption", ANSWER, lines("Dante, segura aí.", 15, "Pronto.", 2, E)),
    # Two questions
    ("several", ANSWER, lines("Dante, como é o boot e quais políticas existem?")),
    ("several", ANSWER, lines("Dante, como é o boot?", 12, "Dante, e o escalonador?")),
    # Mentions: nobody is asking
    ("mention", SILENT, lines("O Dante fez o escalonador.")),
    ("mention", SILENT, lines("Ontem o Dante mandou o código no grupo.", "Ficou bom.")),
    ("mention", SILENT, lines("Essa parte é do Dante, a outra é do Paulo.")),
    ("mention", SILENT, lines("Dante é o cara, né?")),
    ("mention", SILENT, lines("Estou lendo Dante Alighieri, a Divina Comédia.")),
    ("mention", SILENT, lines("O professor perguntou ontem: Dante, como é o boot? E ele soube responder.")),
    ("mention", SILENT, lines("Se o Dante não vier, a gente remarca.")),
    ("mention", SILENT, lines("Alguém viu se o Dante entrou na chamada?")),
    # Addressed to the user, but nothing about the project is asked
    ("social", SILENT, lines("Bom dia, Dante!")),
    ("social", SILENT, lines("Dante, tudo bem com você?")),
    ("social", SILENT, lines("Dante, está me ouvindo?")),
    ("social", SILENT, lines("Dante, seu microfone está no mudo.")),
    ("social", SILENT, lines("Dante, compartilha a tela, por favor.")),
    ("social", SILENT, lines("Valeu, Dante, ficou ótimo.")),
    ("social", SILENT, lines("Dante, a gente começa em cinco minutos.")),
    ("social", SILENT, lines("Dante, pode passar o próximo slide?")),
    # Unfinished or withdrawn
    ("unfinished", SILENT, lines("Dante.")),
    ("unfinished", SILENT, lines("Dante, então...")),
    ("unfinished", SILENT, lines("Dante, posso te perguntar uma coisa?")),
    ("unfinished", SILENT, lines("Dante, a gente estava olhando o kernel e viu o Limine.")),
    ("unfinished", SILENT, lines("Dante, como é o boot? Ah, não, já achei, deixa quieto.")),
    ("unfinished", SILENT, lines("Dante, eu ia perguntar uma coisa, mas esqueci.")),
    # Other people
    ("others", SILENT, lines("Dante já falou.", "Paulo, como funciona o seu driver?")),
    ("others", SILENT, lines("Obrigado, Dante.", 3, "Petra, quer complementar?")),
    ("others", SILENT, lines("O Dante explicou o boot.", "Maria, que horas são?")),
    # Held out: written after the instructions were tuned
    ("held out", ANSWER, lines("Dante, curiosidade minha aqui:", 4, "dá pra bootar em pendrive?")),
    ("held out", ANSWER, lines("Gostaria que o Dante respondesse: o que é o HHDM?")),
    ("held out", ANSWER, lines("Dante, não entendo muito disso, mas o que é uma syscall?")),
    ("held out", ANSWER, lines("Ficou uma dúvida no ar.", "Quem cuida do heap?", "Dante?")),
    ("held out", ANSWER, lines("Dante, me ensina como o processo é criado.")),
    ("held out", ANSWER, lines("Dante, eu apostaria que vocês não têm paginação.", "Ou têm?")),
    ("held out", SILENT, lines("Dante, caiu a sua conexão?")),
    ("held out", SILENT, lines("Dante, parabéns pela apresentação!")),
    ("held out", SILENT, lines("Dante, amanhã a gente se fala às dez.")),
    ("held out", SILENT, lines("Gostei da resposta do Dante.")),
    ("held out", SILENT, lines("Joana, o Dante disse que você sabe do boot. Como é?")),
    ("held out", SILENT, lines("Dante, pera aí que eu já volto.")),
    # No trigger at all
    ("no trigger", SILENT, lines(Q)),
    ("no trigger", SILENT, lines("Diante disso, como seguimos?")),
    ("no trigger", SILENT, lines("Daniel, como funciona o boot?")),
]
