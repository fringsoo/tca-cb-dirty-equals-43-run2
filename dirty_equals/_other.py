import ipaddress
import json
import re
from typing import Any, Callable, Dict, Pattern, TypeVar, overload
from uuid import UUID

from ._base import DirtyEquals
from ._utils import Omit, plain_repr

try:
    from typing import Literal
except ImportError:
    from typing_extensions import Literal  # type: ignore[misc]


_MAC_PATTERNS: Dict[str, Pattern[str]] = {
    'colon': re.compile(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}'),
    'hyphen': re.compile(r'(?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2}'),
    'dot': re.compile(r'(?:[0-9a-fA-F]{4}\.){2}[0-9a-fA-F]{4}'),
    'compact': re.compile(r'[0-9a-fA-F]{12}'),
}


class IsUUID(DirtyEquals[UUID]):
    """
    A class that checks if a value is a valid UUID, optionally checking UUID version.
    """

    def __init__(self, version: Literal[None, 1, 2, 3, 4, 5] = None):
        """
        Args:
            version: The version of the UUID to check, if omitted, all versions are accepted.

        ```py title="IsUUID"
        import uuid
        from dirty_equals import IsUUID

        assert 'edf9f29e-45c7-431c-99db-28ea44df9785' == IsUUID
        assert 'edf9f29e-45c7-431c-99db-28ea44df9785' == IsUUID(4)
        assert 'edf9f29e45c7431c99db28ea44df9785' == IsUUID(4)
        assert 'edf9f29e-45c7-431c-99db-28ea44df9785' != IsUUID(5)
        assert uuid.uuid4() == IsUUID(4)
        ```
        """
        self.version = version
        super().__init__(version or plain_repr('*'))

    def equals(self, other: Any) -> bool:
        if isinstance(other, UUID):
            uuid = other
        elif isinstance(other, str):
            uuid = UUID(other)
            if self.version is not None and uuid.version != self.version:
                return False
        else:
            return False

        if self.version:
            return uuid.version == self.version
        else:
            return True


class IsMac(DirtyEquals[str]):
    """
    A class that checks if a value is a valid MAC address, optionally checking the address format.
    """

    def __init__(self, format: Literal[None, 'colon', 'hyphen', 'dot', 'compact'] = None):
        """
        Args:
            format: The MAC address format to check, if omitted, all supported formats are accepted.

        ```py title="IsMac"
        from dirty_equals import IsMac

        assert '00:1B:44:11:3A:B7' == IsMac
        assert '00-1B-44-11-3A-B7' == IsMac('hyphen')
        assert '001B.4411.3AB7' == IsMac('dot')
        assert '001b44113ab7' == IsMac('compact')
        assert '00:1B:44:11:3A:B7' != IsMac('compact')
        ```
        """
        if format is not None and format not in _MAC_PATTERNS:
            raise TypeError('format must be None, "colon", "hyphen", "dot", or "compact"')

        self.format = format
        super().__init__(plain_repr('*') if format is None else format)

    def equals(self, other: Any) -> bool:
        if not isinstance(other, str):
            return False

        if self.format is None:
            return any(pattern.fullmatch(other) is not None for pattern in _MAC_PATTERNS.values())
        else:
            return _MAC_PATTERNS[self.format].fullmatch(other) is not None


class IsIP(DirtyEquals[Any]):
    """
    A class that checks if a value is a valid IP address or network, optionally checking IP version and netmask.
    """

    def __init__(self, version: Literal[None, 4, 6] = None, *, netmask: Any = None):
        """
        Args:
            version: The IP version to check, if omitted, both IPv4 and IPv6 are accepted.
            netmask: The netmask to check, requires `version` to be set to `4` or `6`.

        Values are parsed with [`ipaddress.ip_network(value, strict=False)`][ipaddress.ip_network], so addresses,
        networks, strings, bytes, integers, and existing `ipaddress` objects are supported.

        ```py title="IsIP"
        import ipaddress
        from dirty_equals import IsIP

        assert '192.168.0.1' == IsIP
        assert b'\xc0\xa8\x00\x01' == IsIP(4)
        assert '2001:db8::1' == IsIP(6)
        assert ipaddress.IPv4Address('192.168.0.1') == IsIP(4)
        assert ipaddress.IPv4Network('192.168.0.0/24') == IsIP(4, netmask=24)
        assert '192.168.0.1/24' == IsIP(4, netmask='255.255.255.0')
        assert '2001:db8::/64' == IsIP(6, netmask='ffff:ffff:ffff:ffff::')
        assert '192.168.0.1' != IsIP(6)
        ```
        """
        if version not in (None, 4, 6):
            raise TypeError('version must be None, 4, or 6')
        if netmask is not None and version is None:
            raise TypeError('To check the netmask you must specify the IP version')

        self.version = version
        self.netmask = netmask
        self._netmask = self._prepare_netmask(version, netmask) if netmask is not None else None
        super().__init__(Omit if version is None else version, netmask=Omit if netmask is None else netmask)

    def equals(self, other: Any) -> bool:
        network = ipaddress.ip_network(other, strict=False)
        if self.version is not None and network.version != self.version:
            return False
        if self._netmask is not None and network.netmask != self._netmask:
            return False
        return True

    @staticmethod
    def _prepare_netmask(
        version: Literal[4, 6, None], netmask: Any
    ) -> Any:
        if version == 4:
            return IsIP._prepare_ipv4_netmask(netmask)
        elif version == 6:
            return IsIP._prepare_ipv6_netmask(netmask)
        else:
            raise TypeError('To check the netmask you must specify the IP version')

    @staticmethod
    def _prepare_ipv4_netmask(netmask: Any) -> ipaddress.IPv4Address:
        try:
            return ipaddress.IPv4Network(('0.0.0.0', netmask)).netmask
        except (ipaddress.NetmaskValueError, TypeError, AttributeError):
            mask = ipaddress.IPv4Address(netmask)
            prefixlen = IsIP._prefixlen_from_netmask(int(mask), 32, netmask)
            return ipaddress.IPv4Network(('0.0.0.0', prefixlen)).netmask

    @staticmethod
    def _prepare_ipv6_netmask(netmask: Any) -> ipaddress.IPv6Address:
        try:
            return ipaddress.IPv6Network(('::', netmask)).netmask
        except (ipaddress.NetmaskValueError, TypeError, AttributeError):
            mask = ipaddress.IPv6Address(netmask)
            prefixlen = IsIP._prefixlen_from_netmask(int(mask), 128, netmask)
            return ipaddress.IPv6Network(('::', prefixlen)).netmask

    @staticmethod
    def _prefixlen_from_netmask(mask: int, max_prefixlen: int, original_netmask: Any) -> int:
        inverted_mask = mask ^ ((1 << max_prefixlen) - 1)
        if inverted_mask & (inverted_mask + 1):
            raise ValueError(f'{original_netmask!r} is not a valid netmask')
        return max_prefixlen - inverted_mask.bit_length()


AnyJson = object
JsonType = TypeVar('JsonType', AnyJson, Any)


class IsJson(DirtyEquals[JsonType]):
    """
    A class that checks if a value is a JSON object, and check the contents of the JSON.
    """

    @overload
    def __init__(self, expected_value: JsonType = AnyJson):
        ...

    @overload
    def __init__(self, **expected_kwargs: Any):
        ...

    def __init__(self, expected_value: JsonType = AnyJson, **expected_kwargs: Any):
        """
        Args:
            expected_value: Value to compare the JSON to, if omitted, any JSON is accepted.
            **expected_kwargs: Keyword arguments forming a dict to compare the JSON to,
                `expected_value` and `expected_kwargs` may not be combined.

        As with any `dirty_equals` type, types can be nested to provide more complex checks.

        !!! note
            Like [`IsInstance`][dirty_equals.IsInstance], `IsJson` can be parameterized or initialised with a value -
            `IsJson[xyz]` is exactly equivalent to `IsJson(xyz)`.

            This allows usage to be analogous to type hints.


        ```py title="IsJson"
        from dirty_equals import IsJson, IsStrictDict, IsPositiveInt

        assert '{"a": 1, "b": 2}' == IsJson
        assert '{"a": 1, "b": 2}' == IsJson(a=1, b=2)
        assert '{"a": 1}' != IsJson(a=2)
        assert 'invalid json' != IsJson
        assert '{"a": 1}' == IsJson(a=IsPositiveInt)
        assert '"just a quoted string"' == IsJson('just a quoted string')

        assert '{"a": 1, "b": 2}' == IsJson[IsStrictDict(a=1, b=2)]
        assert '{"b": 2, "a": 1}' != IsJson[IsStrictDict(a=1, b=2)]
        ```
        """
        if expected_kwargs:
            if expected_value is not AnyJson:
                raise TypeError('IsJson requires either an argument or kwargs, not both')
            self.expected_value: Any = expected_kwargs
        else:
            self.expected_value = expected_value
        super().__init__(plain_repr('*') if expected_value is AnyJson else expected_value)

    def __class_getitem__(cls, expected_type: JsonType) -> 'IsJson[JsonType]':
        return cls(expected_type)

    def equals(self, other: Any) -> bool:
        if isinstance(other, (str, bytes)):
            v = json.loads(other)
            if self.expected_value is AnyJson:
                return True
            else:
                return v == self.expected_value
        else:
            return False


class FunctionCheck(DirtyEquals[Any]):
    """
    Use a function to check if a value "equals" whatever you want to check
    """

    def __init__(self, func: Callable[[Any], bool]):
        """
        Args:
            func: callable that takes a value and returns a bool.

        ```py title="FunctionCheck"
        from dirty_equals import FunctionCheck

        def is_even(x):
            return x % 2 == 0

        assert 2 == FunctionCheck(is_even)
        assert 3 != FunctionCheck(is_even)
        ```
        """
        self.func = func
        super().__init__(plain_repr(func.__name__))

    def equals(self, other: Any) -> bool:
        return self.func(other)
