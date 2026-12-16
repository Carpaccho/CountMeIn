# Ruff на исходной ревизии 1b5babd

Ruff 0.17.7, Python 3.12. Команда `ruff check app tests migrations` с правилами из ruff.toml до исправлений.

```text
app\main.py:1:1: I001 [*] Import block is un-sorted or un-formatted
app\models.py:1:1: I001 [*] Import block is un-sorted or un-formatted
app\payment_api.py:1:1: I001 [*] Import block is un-sorted or un-formatted
migrations\env.py:1:1: I001 [*] Import block is un-sorted or un-formatted
migrations\env.py:4:17: F401 [*] `app.models` imported but unused
migrations\versions\0004_payments.py:8:1: UP035 [*] Import from `collections.abc` instead: `Sequence`
migrations\versions\0004_payments.py:8:1: I001 [*] Import block is un-sorted or un-formatted
migrations\versions\0004_payments.py:16:16: UP007 [*] Use `X | Y` for type annotations
migrations\versions\0004_payments.py:17:16: UP007 [*] Use `X | Y` for type annotations
migrations\versions\0004_payments.py:18:13: UP007 [*] Use `X | Y` for type annotations
tests\test_payment_api.py:1:1: I001 [*] Import block is un-sorted or un-formatted
Found 11 errors.
[*] 11 fixable with `--fix`.
```
