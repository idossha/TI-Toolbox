// A montage from a USB device, for example a phantom with the same cap. Opt-in: the page offers it at ?usb only.
// The device has a vendor-specific interface (class 0xFF) with an IN endpoint. Once that is claimed it sends UTF-8 JSON,
// one montage a line, whenever its montage or a current changes. Nothing is sent to it.
//   {"pairs":[{"plus":"F7","minus":"CP5","mA":1},{"plus":"AF7","minus":"P3","mA":1.5}]}
const VENDOR = 0xff;
export const MOST = 20; // mA a pair: a phantom takes more than the 2 mA the page has for a head

export const offered = () => 'usb' in navigator && new URLSearchParams(location.search).has('usb');

/** One line as the page's two pairs. Throws on anything the page could not show: `names` are the cap's. */
export function parseMontage(line, names) {
  const { pairs } = JSON.parse(line);
  if (pairs.length !== 2) throw new Error('not two pairs');
  const slots = pairs.flatMap(({ plus, minus }) => [plus, minus]);
  if (new Set(slots).size !== 4 || !slots.every((name) => names.includes(name))) throw new Error('not four electrodes of this cap');
  if (!pairs.every(({ mA }) => typeof mA === 'number' && mA >= 0 && mA <= MOST)) throw new Error(`a current outside 0 to ${MOST} mA`);
  return pairs;
}

/** Asks the visitor for a device and opens it. Resolves to a function that reads lines until the device goes, then throws. */
export async function connect() {
  const device = await navigator.usb.requestDevice({ filters: [{ classCode: VENDOR }] });
  await device.open();
  if (!device.configuration) await device.selectConfiguration(1);
  const isIn = (e) => e.direction === 'in';
  const from = device.configuration.interfaces.find(({ alternate: a }) => a.interfaceClass === VENDOR && a.endpoints.some(isIn));
  if (!from) throw new Error('no vendor-specific interface with an IN endpoint');
  await device.claimInterface(from.interfaceNumber);
  const { endpointNumber, packetSize } = from.alternate.endpoints.find(isIn);
  return async (onLine) => {
    const decoder = new TextDecoder();
    for (let rest = ''; ;) {
      const { data, status } = await device.transferIn(endpointNumber, packetSize);
      if (status !== 'ok') throw new Error(`USB transfer: ${status}`);
      const lines = (rest + decoder.decode(data, { stream: true })).split('\n');
      rest = lines.pop();
      lines.filter((line) => line.trim()).forEach(onLine);
    }
  };
}
