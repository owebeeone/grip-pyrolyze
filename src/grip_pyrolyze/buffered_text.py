"""Local text buffering for inputs backed by an asynchronously updated model."""

from dataclasses import InitVar, dataclass, field


@dataclass(eq=False)
class BufferedTextInput:
    """Keep one buffer per mounted input, initialized with its model text.

    On a native text change, call :meth:`record_edit` synchronously and refresh
    the input binding if it returns true. Publish edits through the backend's
    usual handler. When rendering, pass the model and current native text to
    :meth:`value_for_model`.

    Use ``hold_draft=True`` for inputs whose model normalizes text. In that
    mode the raw draft is shown until :meth:`finish_edit`, and the renderer
    can omit the native text argument.

    Echo tracking assumes an ordered stream of model updates. A model value
    matching an outstanding edit is treated as an echo. Start a new buffer
    when replacing the document or changing the identity of the input.
    """

    initial_text: InitVar[str]
    hold_draft: bool = field(default=False, kw_only=True)
    _draft: str | None = field(default=None, init=False, repr=False)
    _confirmed: str = field(init=False)
    _rendered: str = field(init=False)
    _pending: list[str] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self, initial_text: str) -> None:
        self._confirmed = initial_text
        self._rendered = initial_text

    @property
    def is_editing(self) -> bool:
        """Whether a draft is held in commit-on-finish mode."""
        return self.hold_draft and self._draft is not None

    def record_edit(self, text: str) -> bool:
        """Record native text and report whether it differs from the last render."""
        self._draft = text
        if not self.hold_draft:
            self._pending.append(text)
        return text != self._rendered

    def value_for_model(self, model_text: str, native_text: str | None = None) -> str:
        """Keep local text for unchanged values and echoes, or apply a replacement."""
        if self.hold_draft:
            value = model_text if self._draft is None else self._draft
            self._rendered = value
            return value
        if native_text is None:
            native_text = self._rendered if self._draft is None else self._draft
        if model_text == self._confirmed:
            if native_text == model_text:
                self._pending.clear()
            value = native_text
        elif model_text in self._pending:
            del self._pending[: self._pending.index(model_text) + 1]
            self._confirmed = model_text
            value = native_text
        else:
            self._pending.clear()
            self._confirmed = model_text
            self._draft = None
            value = model_text
        self._rendered = value
        return value

    def finish_edit(self, model_text: str) -> str:
        """End editing and display the current model text."""
        self._pending.clear()
        self._draft = None
        self._confirmed = self._rendered = model_text
        return model_text
