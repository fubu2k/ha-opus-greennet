using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Text;

namespace OpusHaBackup.Services;

/// <summary>A Home Assistant instance found in the local network.</summary>
/// <param name="Name">Its location name, as set in Home Assistant.</param>
/// <param name="Url">The address to connect to.</param>
public sealed record DiscoveredHa(string Name, Uri Url);

/// <summary>
/// Finds Home Assistant over mDNS (service <c>_home-assistant._tcp</c>).
/// </summary>
/// <remarks>
/// Sends one query per network interface from an ephemeral port; Home Assistant
/// answers by unicast (RFC 6762, section 6.7). Needs UDP 5353 to 224.0.0.251 in
/// the same network segment. Across VLANs only with an mDNS reflector (UniFi:
/// "mDNS" / "Multicast DNS" for both networks); otherwise type the address.
/// Answers are untrusted input: they are parsed with bounds checks, and only
/// http and https addresses are offered, nothing is connected automatically.
/// </remarks>
public static class HaDiscovery
{
    private const string ServiceName = "_home-assistant._tcp.local";
    private const ushort TypeA = 1;
    private const ushort TypePtr = 12;
    private const ushort TypeTxt = 16;
    private const ushort TypeSrv = 33;
    private static readonly IPEndPoint MdnsGroup = new(IPAddress.Parse("224.0.0.251"), 5353);

    /// <summary>Looks for Home Assistant for the given time.</summary>
    public static async Task<IReadOnlyList<DiscoveredHa>> FindAsync(TimeSpan timeout, CancellationToken cancellationToken)
    {
        var found = new Dictionary<string, DiscoveredHa>(StringComparer.OrdinalIgnoreCase);
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        deadline.CancelAfter(timeout);
        var listeners = LocalAddresses().Select(address => QueryAsync(address, found, deadline.Token)).ToList();
        await Task.WhenAll(listeners).ConfigureAwait(false);
        cancellationToken.ThrowIfCancellationRequested();
        if (found.Count == 0)
        {
            await TryDefaultNameAsync(found).ConfigureAwait(false);
        }

        lock (found)
        {
            return found.Values.OrderBy(item => item.Name, StringComparer.CurrentCultureIgnoreCase).ToList();
        }
    }

    private static IEnumerable<IPAddress> LocalAddresses() =>
        NetworkInterface.GetAllNetworkInterfaces()
            .Where(nic => nic.OperationalStatus == OperationalStatus.Up
                && nic.SupportsMulticast
                && nic.NetworkInterfaceType != NetworkInterfaceType.Loopback)
            .SelectMany(nic => nic.GetIPProperties().UnicastAddresses)
            .Select(unicast => unicast.Address)
            .Where(address => address.AddressFamily == AddressFamily.InterNetwork)
            .Distinct();

    private static async Task QueryAsync(IPAddress local, Dictionary<string, DiscoveredHa> found, CancellationToken token)
    {
        using var udp = new UdpClient(new IPEndPoint(local, 0));
        try
        {
            udp.Client.SetSocketOption(SocketOptionLevel.IP, SocketOptionName.MulticastInterface, local.GetAddressBytes());
            var query = BuildQuery();
            await udp.SendAsync(query, MdnsGroup, token).ConfigureAwait(false);
            while (!token.IsCancellationRequested)
            {
                var answer = await udp.ReceiveAsync(token).ConfigureAwait(false);
                if (answer.RemoteEndPoint.Port != 5353)
                {
                    continue;
                }

                foreach (var item in Parse(answer.Buffer, answer.RemoteEndPoint.Address))
                {
                    lock (found)
                    {
                        found[item.Url.ToString()] = item;
                    }
                }
            }
        }
        catch (OperationCanceledException)
        {
            // Time is up.
        }
        catch (SocketException)
        {
            // Interface without multicast route, or blocked: try the others.
        }
    }

    private static async Task TryDefaultNameAsync(Dictionary<string, DiscoveredHa> found)
    {
        // Windows resolves .local names over mDNS itself; covers a default install.
        try
        {
            var addresses = await Dns.GetHostAddressesAsync("homeassistant.local", AddressFamily.InterNetwork).ConfigureAwait(false);
            if (addresses.Length > 0)
            {
                var url = new Uri($"http://{addresses[0]}:8123");
                found[url.ToString()] = new DiscoveredHa("homeassistant.local", url);
            }
        }
        catch (SocketException)
        {
            // Not found.
        }
    }

    private static byte[] BuildQuery()
    {
        var packet = new List<byte> { 0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 };
        foreach (var label in ServiceName.Split('.'))
        {
            var bytes = Encoding.ASCII.GetBytes(label);
            packet.Add((byte)bytes.Length);
            packet.AddRange(bytes);
        }

        packet.AddRange([0x00, 0x00, (byte)TypePtr, 0x00, 0x01]);
        return [.. packet];
    }

    /// <summary>Reads the answers of one mDNS packet; malformed packets yield nothing.</summary>
    internal static List<DiscoveredHa> Parse(byte[] packet, IPAddress sender)
    {
        var result = new List<DiscoveredHa>();
        try
        {
            var reader = new DnsReader(packet);
            var questions = reader.UInt16At(4);
            var records = reader.UInt16At(6) + reader.UInt16At(8) + reader.UInt16At(10);
            reader.Position = 12;
            for (var i = 0; i < questions; i++)
            {
                reader.ReadName();
                reader.Position += 4;
            }

            var texts = new Dictionary<string, Dictionary<string, string>>(StringComparer.OrdinalIgnoreCase);
            var services = new Dictionary<string, (string Target, int Port)>(StringComparer.OrdinalIgnoreCase);
            var hosts = new Dictionary<string, IPAddress>(StringComparer.OrdinalIgnoreCase);
            for (var i = 0; i < records; i++)
            {
                var owner = reader.ReadName();
                var type = reader.ReadUInt16();
                reader.Position += 6;
                var length = reader.ReadUInt16();
                var end = reader.Position + length;
                if (end > packet.Length)
                {
                    return result;
                }

                switch (type)
                {
                    case TypeTxt:
                        texts[owner] = ReadTxt(packet, reader.Position, end);
                        break;
                    case TypeSrv:
                        reader.Position += 4;
                        var port = reader.ReadUInt16();
                        services[owner] = (reader.ReadName(), port);
                        break;
                    case TypeA when length == 4:
                        hosts[owner] = new IPAddress(packet.AsSpan(reader.Position, 4));
                        break;
                }

                reader.Position = end;
            }

            foreach (var (owner, values) in texts)
            {
                if (!owner.EndsWith(ServiceName, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                var name = values.GetValueOrDefault("location_name") ?? owner.Split('.')[0];
                var url = Candidate(values.GetValueOrDefault("internal_url"))
                    ?? Candidate(values.GetValueOrDefault("base_url"));
                if (url is null && services.TryGetValue(owner, out var service))
                {
                    var address = hosts.GetValueOrDefault(service.Target) ?? sender;
                    url = new Uri($"http://{address}:{service.Port}");
                }

                url ??= new Uri($"http://{sender}:8123");
                result.Add(new DiscoveredHa(name, url));
            }
        }
        catch (Exception ex) when (ex is IndexOutOfRangeException or ArgumentException or InvalidDataException)
        {
            // Malformed packet: ignore it.
        }

        return result;
    }

    private static Uri? Candidate(string? value) =>
        Uri.TryCreate(value, UriKind.Absolute, out var url)
        && (url.Scheme == Uri.UriSchemeHttp || url.Scheme == Uri.UriSchemeHttps)
        && url.Host.Length > 0
            ? url
            : null;

    private static Dictionary<string, string> ReadTxt(byte[] packet, int start, int end)
    {
        var values = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var position = start;
        while (position < end)
        {
            var length = packet[position++];
            if (position + length > end)
            {
                break;
            }

            var entry = Encoding.UTF8.GetString(packet, position, length);
            position += length;
            var split = entry.IndexOf('=', StringComparison.Ordinal);
            if (split > 0)
            {
                values[entry[..split]] = entry[(split + 1)..];
            }
        }

        return values;
    }

    private sealed class DnsReader(byte[] packet)
    {
        public int Position { get; set; }

        public ushort UInt16At(int offset) => (ushort)((packet[offset] << 8) | packet[offset + 1]);

        public ushort ReadUInt16()
        {
            var value = UInt16At(Position);
            Position += 2;
            return value;
        }

        public string ReadName()
        {
            var labels = new List<string>();
            var position = Position;
            var jumped = false;
            for (var jumps = 0; ; )
            {
                var length = packet[position];
                if (length == 0)
                {
                    position++;
                    break;
                }

                if ((length & 0xC0) == 0xC0)
                {
                    if (++jumps > 16)
                    {
                        throw new InvalidDataException("Zu viele Verweise im Namen.");
                    }

                    var target = ((length & 0x3F) << 8) | packet[position + 1];
                    if (!jumped)
                    {
                        Position = position + 2;
                        jumped = true;
                    }

                    position = target;
                    continue;
                }

                labels.Add(Encoding.UTF8.GetString(packet, position + 1, length));
                position += length + 1;
            }

            if (!jumped)
            {
                Position = position;
            }

            return string.Join('.', labels);
        }
    }
}
