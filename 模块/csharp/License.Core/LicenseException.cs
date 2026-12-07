namespace LicenseCore;

/// <summary>Base class for all license related failures.</summary>
public class LicenseException : Exception
{
    public LicenseException(string message) : base(message) { }
    public LicenseException(string message, Exception inner) : base(message, inner) { }
}

public sealed class MalformedLicense : LicenseException
{
    public MalformedLicense(string message) : base(message) { }
}

public sealed class BadSignature : LicenseException
{
    public BadSignature(string message) : base(message) { }
    public BadSignature(string message, Exception inner) : base(message, inner) { }
}

public sealed class WrongProduct : LicenseException
{
    public WrongProduct(string message) : base(message) { }
}

public sealed class WrongMachine : LicenseException
{
    public WrongMachine(string message) : base(message) { }
}

public sealed class LicenseExpired : LicenseException
{
    public LicenseExpired(string message) : base(message) { }
}

public sealed class NotYetValid : LicenseException
{
    public NotYetValid(string message) : base(message) { }
}

public sealed class NotEntitled : LicenseException
{
    public NotEntitled(string message) : base(message) { }
}

public sealed class UnwrapError : LicenseException
{
    public UnwrapError(string message) : base(message) { }
    public UnwrapError(string message, Exception inner) : base(message, inner) { }
}

public sealed class ClockRollback : LicenseException
{
    public ClockRollback(string message) : base(message) { }
}
