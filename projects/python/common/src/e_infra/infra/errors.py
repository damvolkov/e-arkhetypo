"""infra/errors: the one root of every error — each layer imports its exceptions from here, none defines its own.

`CoreError` is the root. Five branches hang from it, one per kind of module: `ProviderError` (a provider failed at its
border), `EngineError`, `ProcessorError`, `OpsError` and `ServiceError` — the slot of a project's own business, the
one layer that never travels, so the tree names the branch and the project fills it. Providers translate the exceptions of their library into the
provider branch; no upper layer imports a library's own.

A provider fails as a **driver** (`DriverError`: a system outside the process) or as an **adapter** (`AdapterError`: a
library inside it). A capability met on both natures raises an error that is honestly both: `CacheError` (theine in
memory, Postgres over the wire) and `DocumentError` (docling-serve over HTTP, docling in process) inherit
`DriverError` and `AdapterError` at once, so `except DriverError` and `except AdapterError` each catch the failure of
the nature they guard."""

from enum import StrEnum


##### ROOT #####
class CoreError(Exception):
    """All e-core exceptions inherit from this root."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


##### PROVIDERS #####
class ProviderError(CoreError):
    """A provider failed at its border: what a third-party library raised, or a call on a provider that is not open."""


class DriverError(ProviderError):
    """A system outside the process failed: unreachable, refusing, slow, or answering outside its contract."""


class AdapterError(ProviderError):
    """A library inside the process failed: it refused its input, or the provider it wraps is not open."""


class DatabaseError(DriverError):
    """A database that cannot be reached, or refuses a statement. `sqlstate` and `constraint_name` when the server
    named them: a unique violation is `23505` and its constraint — the one refusal a caller branches on."""

    def __init__(self, message: str, *, sqlstate: str | None = None, constraint_name: str | None = None) -> None:
        super().__init__(message)
        self.sqlstate, self.constraint_name = sqlstate, constraint_name


class StoreError(DriverError):
    """A key-value store that cannot be reached."""


class QueueError(DriverError):
    """A durable queue that cannot be reached: the work falls back to memory."""


class BlobError(DriverError):
    """An object store that cannot be reached or refused the operation."""


class BlobNotFoundError(BlobError, LookupError):
    """No object at the key."""


class BlobPreconditionError(BlobError):
    """A conditional write whose generation no longer holds: another writer came first."""


class HTTPError(DriverError):
    """An HTTP exchange that failed: unreachable, a non-2xx answer (its `status`), or a body that is not JSON."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class HTTPTimeoutError(HTTPError, TimeoutError):
    """An HTTP exchange that outlasted its bound, headers or body."""


class TelemetryError(DriverError):
    """A tracer that is not open, or whose collector cannot be reached."""


class ModelError(DriverError):
    """A model server that answered nothing usable: refused an item, or spoke outside the contract."""


class TruncatedError(ModelError):
    """The model's answer hit its output ceiling before it was whole: asking for less in one call fixes it."""


class RefusalError(ModelError):
    """A model that declined to answer: its safety filter, a blocked prompt, a recitation."""


class ReplayMissError(ModelError, LookupError):
    """A call replayed from the cache that the cache does not hold: in REPLAY no model is asked."""


class InvalidOutputError(ModelError):
    """A model that kept answering outside the contract, past its retries."""


class TriplesError(AdapterError, ValueError):
    """RDF a triple store refused: data that does not parse, SPARQL that does not compile or run."""


class ShapesError(AdapterError, ValueError):
    """Data or shapes a SHACL engine could not read."""


class ParseError(AdapterError):
    """A document, page or web page an in-process reader could not read."""


class CacheError(DriverError, AdapterError):
    """A cache that is not open, or whose backend failed — the capability is met in memory and over the wire."""


class DocumentError(DriverError, AdapterError):
    """A document conversion that failed — the capability is met by a server and by a library in process."""


##### ENGINES #####
class EngineError(CoreError):
    """An engine refused a request before touching any resource."""


class DispatchError(EngineError):
    """The dispatch engine refused a work or a schedule."""


class ScheduleError(DispatchError, ValueError):
    """A schedule whose cron is no cron expression."""


class UnknownWorkError(DispatchError, LookupError):
    """A schedule naming a kind no work is registered for."""


class ReleaseError(EngineError):
    """A release the engine could not publish, find or trust."""


class ReleaseConflictError(ReleaseError):
    """The release moved since the proposal was made, or another writer published first."""


class ReleaseNotFoundError(ReleaseError, LookupError):
    """No release of that version on the current chain."""


class ReleaseCorruptError(ReleaseError):
    """A release file whose bytes no longer match the sha256 its manifest recorded."""


class AuthError(EngineError):
    """Root of every refused identity: a key nobody holds, a name that makes no account, a caller short of an access."""


class UnknownTokenError(AuthError):
    """A bearer nobody holds, revoked or expired."""


class AuthClosedError(AuthError):
    """No secret: no account can be made."""


class AuthNameError(AuthError):
    """A name that is not a plain account name."""


class RefusedError(AuthError):
    """A known caller short of what the entry demands."""


class AnonymousError(RefusedError):
    """Nobody, at an entry that takes an account: a key is missing."""


class ForbiddenError(RefusedError):
    """An account, at an entry its role does not reach."""


class MCPError(EngineError):
    """The MCP engine refused to start: a route that cannot be a tool."""


class MCPRegistryError(MCPError, ValueError):
    """A route that cannot be a tool, or a tool declared twice."""


##### PROCESSORS #####
class ProcessorError(CoreError):
    """A processor refused its input."""


class MDError(ProcessorError, RuntimeError):
    """The processor refused the input before any conversion: not a format it knows, or too big."""


class UnsupportedFormatError(MDError):
    """No format was detected from the bytes and name: outside the spectrum, so it is not guessed."""


class InputTooLargeError(MDError):
    """The file crosses MD_MAX_INPUT_BYTES: rejected before the engine is invoked."""


class ZipBombError(MDError):
    """The archive crosses MD_ZIP_MAX_ENTRIES or MD_ZIP_MAX_BYTES: its members are never read."""


##### OPS #####
class OpsError(CoreError):
    """An agnostic tool refused its input."""


class ComposeError(OpsError, ValueError):
    """A fragment, a selection or a policy the compose engine refuses to interpret."""


class RegistryError(OpsError, ValueError):
    """An empty scope, a syntax the parser refuses, or a discover target the registry will not interpret."""


class FileError(OpsError, TypeError):
    """A discover target the file tool refuses to interpret."""


class LogoError(OpsError, ValueError):
    """A name, prefix or color the generator refuses to render."""


class CryptoError(OpsError):
    """The crypto engine refused: key material missing, corrupt input or failed decryption."""


class TokenFailure(StrEnum):
    """Distinct reasons a JWT token will not pass validation."""

    ### Count "." ≠ JWS(2) / JWE(4).
    MALFORMED = "malformed"
    ### Exp claim validation failed.
    EXPIRED = "expired"
    ### Signature mismatch with our keys.
    FORGED = "forged"
    ### Issuer/audience mismatch.
    INVALID_CLAIM = "invalid_claim"
    ### Decrypted payload was None.
    EMPTY_JWE = "empty_jwe"
    ### Required claim absent.
    MISSING_FIELD = "missing_field"


class TokenError(CryptoError):
    """A token that will not pass: malformed, forged, expired or failing its claim registry."""

    def __init__(self, message: str, *, kind: TokenFailure = TokenFailure.MALFORMED) -> None:
        super().__init__(message)
        self.kind = kind


##### STATE #####
class UnmountedError(CoreError):
    """A branch of a typed root read before its lifespan mounted it: `branch` names it."""

    def __init__(self, branch: str) -> None:
        super().__init__(f"the {branch} branch is not mounted: its lifespan has not run")
        self.branch = branch


class SealedError(CoreError, RuntimeError):
    """A sealed root written to: the graph is built at startup, mutated never. `branch` names the one refused."""

    def __init__(self, branch: str) -> None:
        super().__init__(f"sealed state: the {branch} branch is mutated never after startup")
        self.branch = branch


##### SERVICES #####
class ServiceError(CoreError):
    """A service — the project's own business — refused or failed a decision of its own: its errors hang here."""
