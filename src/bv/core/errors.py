class BVError(Exception):
    """Base error for broker-verify."""


class ConfigError(BVError):
    pass


class IntakeError(BVError):
    pass


class ParseError(BVError):
    pass


class ExtractionError(BVError):
    pass


class VerificationError(BVError):
    pass
