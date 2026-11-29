"""Validação de entrada. Toda falha vira 400 {codigo: VALIDACAO, mensagem}."""
import datetime
from decimal import Decimal, InvalidOperation

from .http import BRT, bad_request


def require_object(value, nome: str = "corpo") -> dict:
    if not isinstance(value, dict):
        raise bad_request(f"{nome} deve ser um objeto JSON")
    return value


def require_list(value, nome: str, min_items: int = 0) -> list:
    if not isinstance(value, list):
        raise bad_request(f"'{nome}' deve ser uma lista")
    if len(value) < min_items:
        raise bad_request(f"'{nome}' deve ter ao menos {min_items} item(ns)")
    return value


def string(d: dict, key: str, required: bool = True, max_len: int = 120):
    v = d.get(key)
    if v is None:
        if required:
            raise bad_request(f"'{key}' é obrigatório")
        return None
    if not isinstance(v, str):
        raise bad_request(f"'{key}' deve ser texto")
    v = " ".join(v.split())
    if required and not v:
        raise bad_request(f"'{key}' não pode ser vazio")
    if len(v) > max_len:
        raise bad_request(f"'{key}' deve ter no máximo {max_len} caracteres")
    return v or None


def integer(d: dict, key: str, required: bool = True, minimum: int = None, maximum: int = None):
    v = d.get(key)
    if v is None:
        if required:
            raise bad_request(f"'{key}' é obrigatório")
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not v.is_integer()):
        raise bad_request(f"'{key}' deve ser um número inteiro")
    v = int(v)
    if minimum is not None and v < minimum:
        raise bad_request(f"'{key}' deve ser maior ou igual a {minimum}")
    if maximum is not None and v > maximum:
        raise bad_request(f"'{key}' deve ser menor ou igual a {maximum}")
    return v


def number(d: dict, key: str, minimum: float = 0, maximum: float = None, exclusive_min: bool = False) -> Decimal:
    v = d.get(key)
    if v is None:
        raise bad_request(f"'{key}' é obrigatório")
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise bad_request(f"'{key}' deve ser numérico")
    try:
        dv = Decimal(str(v))
    except InvalidOperation:  # pragma: no cover
        raise bad_request(f"'{key}' deve ser numérico")
    if not dv.is_finite():
        raise bad_request(f"'{key}' deve ser numérico")
    if exclusive_min and dv <= Decimal(str(minimum)):
        raise bad_request(f"'{key}' deve ser maior que {minimum}")
    if not exclusive_min and dv < Decimal(str(minimum)):
        raise bad_request(f"'{key}' deve ser maior ou igual a {minimum}")
    if maximum is not None and dv > Decimal(str(maximum)):
        raise bad_request(f"'{key}' deve ser menor ou igual a {maximum}")
    return dv.quantize(Decimal("0.01"))


def parse_date(value, key: str) -> datetime.date:
    if not isinstance(value, str):
        raise bad_request(f"'{key}' deve ser uma data no formato AAAA-MM-DD")
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        raise bad_request(f"'{key}' deve ser uma data no formato AAAA-MM-DD")


def date_field(d: dict, key: str) -> datetime.date:
    if d.get(key) is None:
        raise bad_request(f"'{key}' é obrigatório")
    return parse_date(d[key], key)


def datetime_field(d: dict, key: str) -> datetime.datetime:
    """ISO 8601. Sem fuso explícito, assume horário de Brasília."""
    v = d.get(key)
    if v is None:
        raise bad_request(f"'{key}' é obrigatório")
    if not isinstance(v, str):
        raise bad_request(f"'{key}' deve ser data e hora ISO 8601")
    try:
        dt = datetime.datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        raise bad_request(f"'{key}' deve ser data e hora ISO 8601 (ex.: 2026-11-27T12:30:00-03:00)")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=BRT)
    return dt


def choice(d: dict, key: str, options) -> str:
    v = d.get(key)
    if v is None:
        raise bad_request(f"'{key}' é obrigatório")
    if v not in options:
        raise bad_request(f"'{key}' deve ser um de: {', '.join(options)}")
    return v


# ---------- query string ----------

def query_int(query: dict, key: str, required: bool = False):
    v = query.get(key)
    if v in (None, ""):
        if required:
            raise bad_request(f"parâmetro '{key}' é obrigatório")
        return None
    try:
        iv = int(v)
    except ValueError:
        raise bad_request(f"parâmetro '{key}' deve ser inteiro")
    if iv < 1:
        raise bad_request(f"parâmetro '{key}' deve ser positivo")
    return iv


def query_date(query: dict, key: str, required: bool = False):
    v = query.get(key)
    if v in (None, ""):
        if required:
            raise bad_request(f"parâmetro '{key}' é obrigatório")
        return None
    return parse_date(v, key)


def query_str(query: dict, key: str, max_len: int = 120):
    v = query.get(key)
    if v is None:
        return None
    v = " ".join(v.split())
    if len(v) > max_len:
        raise bad_request(f"parâmetro '{key}' deve ter no máximo {max_len} caracteres")
    return v or None


def path_id(params: dict, key: str) -> int:
    try:
        v = int(params[key])
    except (KeyError, ValueError):
        raise bad_request(f"'{key}' inválido")
    if v < 1:
        raise bad_request(f"'{key}' inválido")
    return v


def like_pattern(term: str) -> str:
    """Busca parcial com ILIKE, escapando curingas digitados pelo usuário."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
