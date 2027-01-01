# Support package

A report about your gateway and its devices for the people who can help: the support
of the manufacturer, an electrician, or the developers of the gateway. Choose **Make
support package** under **More tasks** on **Start** of the **Opus GreenNet Bridge** page. Only
administrators can open it.

1. Write what it is about, for example since when a blind stops halfway.
2. Choose up to 5 affected devices, if there are any. The other questions are optional,
   but support usually asks them first: since when, whether the wall switch still works,
   what you have tried, and how to reach you.
3. Look through the report.
4. **Print or save as PDF**. For the developers of the gateway, attach the file from
   **Data for developers (JSON)** as well.

The integration sends the report to nobody, and what you write is not stored. Making
it reads what the gateway keeps in memory. Nothing is sent over the radio and nothing is
changed. If the gateway does not answer, the report says so and holds what Home
Assistant still knows.

## What is in it

**Part 1, for support and electricians:**

- your description, connection, firmware and running time of the gateway
- the affected devices with firmware, signal strength and links
- what stands out in the [system check](system-check.md)
- failed radio operations by device, next to its signal strength
- devices that cannot be read or set by radio, for example because of a wrong security
  code (the code itself is not in the report)
- the installed products with [article number](backup-page.md#article-numbers) and
  firmware, and where the same product has different firmware
- signal strength and firmware of every actuator, the weakest first
- the travel times stored in the blinds; a wrong one is a usual reason for a blind that
  stops in the wrong place
- which wall switch or sensor controls which device, as in the [link plan](link-plan.md)
- the devices that work as repeaters

**Part 2, for developers:** versions, services and running time of the gateway, lost
connections, the failed radio requests of Home Assistant with status codes, and all
devices with ID, product ID, profile, versions and
[reception](system-check.md#reception-over-the-last-days), and all links with profile and
channel. For each affected device
there are also its settings, links, reception per day and the newest telegrams the
gateway remembers.

The PDF shows at most 40 failed requests and 60 telegrams per device. The JSON file has
all recorded requests and up to 500 telegrams, as codes and values with fixed names
(`format_version` 1).

## What is not in it

- Passwords, access tokens, keys, security codes and Wi-Fi data. Only fields the
  integration knows are taken over; a setting it does not know is named without its value.
- The full ID of the gateway. On older gateways it is the factory password, so only
  the last four characters are shown. Tell it to support yourself if they need it.
- The address and the serial number of the gateway.
- Your notes about devices, and what a failed request was to send.

Names and rooms of your devices are in it. The telegrams of an affected device also
show when it was switched. Choose no device if you do not want that, and do not write a
password in the description: it is printed as you wrote it.
