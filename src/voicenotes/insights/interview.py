from __future__ import annotations

from collections.abc import Callable

from ..text.cleanup import base_language
from ..types import LanguageModel
from .answers import AnswerError, parse_verdict
from .dates import LANGUAGES_WITH_DATES
from .errors import InsightsError
from .prompts import Prompts, prompts_for

ANSWER_TOKENS = 1200
VERDICT_TOKENS = 40


class Interview:
    prompts: Prompts
    knows_dates: bool

    def __init__(self, model: LanguageModel, language: str | None) -> None:
        self.prompts, self._language = prompts_for(language)
        self.knows_dates = base_language(language) in LANGUAGES_WITH_DATES
        self._model = model
        self._system = self.prompts.system.format(language=self._language)

    def ask[Parsed](self, template: str, transcript: str, parse: Callable[[str], Parsed]) -> Parsed:
        question = template.format(transcript=transcript, language=self._language)
        try:
            return parse(self._model.generate(self._system, question, ANSWER_TOKENS))
        except AnswerError as error:
            again = f"{question}\n\n{self.prompts.retry.format(problem=error)}"
        try:
            return parse(self._model.generate(self._system, again, ANSWER_TOKENS))
        except AnswerError as error:
            raise InsightsError(f"{self._model.name} gave no usable answer twice: {error}.") from error

    def assigns_something(self, sentence: str, context: str) -> bool:
        question = self.prompts.judge.format(context=context, sentence=sentence)
        try:
            return parse_verdict(self._model.generate(self.prompts.judge_system, question, VERDICT_TOKENS))
        except AnswerError:
            return False
