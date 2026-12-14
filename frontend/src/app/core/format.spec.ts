import { formatClock, speakerColor } from './format';

describe('formatClock', () => {
  it('formats minutes and hours', () => {
    expect(formatClock(75.4)).toBe('1:15');
    expect(formatClock(3725)).toBe('1:02:05');
    expect(formatClock(null)).toBe('–');
  });
});

describe('speakerColor', () => {
  it('cycles through the palette', () => {
    expect(speakerColor(0)).toBe(speakerColor(7));
  });
});
