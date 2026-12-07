using System.Globalization;
using System.Text;
using System.Text.Json;

namespace LicenseCore;

/// <summary>
/// Canonical JSON compatible with Python's
/// json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).
/// Used for signatures and AES-GCM associated data.
/// </summary>
public static class CanonicalJson
{
    public static byte[] ToBytes(JsonElement element)
    {
        var builder = new StringBuilder();
        WriteElement(builder, element);
        return Encoding.UTF8.GetBytes(builder.ToString());
    }

    public static string ToText(JsonElement element)
        => Encoding.UTF8.GetString(ToBytes(element));

    public static byte[] ToBytes(object? value)
    {
        var builder = new StringBuilder();
        WriteValue(builder, value);
        return Encoding.UTF8.GetBytes(builder.ToString());
    }

    public static JsonElement Parse(byte[] utf8)
    {
        using var document = JsonDocument.Parse(utf8);
        return document.RootElement.Clone();
    }

    private static void WriteElement(StringBuilder builder, JsonElement element)
    {
        switch (element.ValueKind)
        {
            case JsonValueKind.Object:
                builder.Append('{');
                var first = true;
                foreach (var property in element.EnumerateObject()
                             .OrderBy(item => item.Name, StringComparer.Ordinal))
                {
                    if (!first) builder.Append(',');
                    first = false;
                    WriteString(builder, property.Name);
                    builder.Append(':');
                    WriteElement(builder, property.Value);
                }
                builder.Append('}');
                break;
            case JsonValueKind.Array:
                builder.Append('[');
                var firstItem = true;
                foreach (var item in element.EnumerateArray())
                {
                    if (!firstItem) builder.Append(',');
                    firstItem = false;
                    WriteElement(builder, item);
                }
                builder.Append(']');
                break;
            case JsonValueKind.String:
                WriteString(builder, element.GetString() ?? "");
                break;
            case JsonValueKind.Number:
                // Claims in this protocol are integers; keep the original text
                // so a large timestamp is never reformatted.
                builder.Append(element.GetRawText());
                break;
            case JsonValueKind.True:
                builder.Append("true");
                break;
            case JsonValueKind.False:
                builder.Append("false");
                break;
            case JsonValueKind.Null:
                builder.Append("null");
                break;
            default:
                throw new LicenseException("规范 JSON 里出现不支持的值类型");
        }
    }

    private static void WriteValue(StringBuilder builder, object? value)
    {
        switch (value)
        {
            case null:
                builder.Append("null");
                return;
            case string text:
                WriteString(builder, text);
                return;
            case bool flag:
                builder.Append(flag ? "true" : "false");
                return;
            case sbyte or byte or short or ushort or int or uint or long or ulong:
                builder.Append(Convert.ToString(value, CultureInfo.InvariantCulture));
                return;
            case IDictionary<string, object?> map:
                builder.Append('{');
                var first = true;
                foreach (var entry in map.OrderBy(item => item.Key, StringComparer.Ordinal))
                {
                    if (!first) builder.Append(',');
                    first = false;
                    WriteString(builder, entry.Key);
                    builder.Append(':');
                    WriteValue(builder, entry.Value);
                }
                builder.Append('}');
                return;
            case System.Collections.IEnumerable list:
                builder.Append('[');
                var firstItem = true;
                foreach (var item in list)
                {
                    if (!firstItem) builder.Append(',');
                    firstItem = false;
                    WriteValue(builder, item);
                }
                builder.Append(']');
                return;
            default:
                throw new LicenseException("规范 JSON 里出现不支持的值类型：" + value.GetType().Name);
        }
    }

    private static void WriteString(StringBuilder builder, string text)
    {
        builder.Append('"');
        foreach (var character in text)
        {
            switch (character)
            {
                case '"': builder.Append("\\\""); break;
                case '\\': builder.Append("\\\\"); break;
                case '\b': builder.Append("\\b"); break;
                case '\f': builder.Append("\\f"); break;
                case '\n': builder.Append("\\n"); break;
                case '\r': builder.Append("\\r"); break;
                case '\t': builder.Append("\\t"); break;
                default:
                    if (character < 0x20)
                    {
                        builder.Append("\\u");
                        builder.Append(((int)character).ToString("x4", CultureInfo.InvariantCulture));
                    }
                    else
                    {
                        builder.Append(character);
                    }
                    break;
            }
        }
        builder.Append('"');
    }
}
