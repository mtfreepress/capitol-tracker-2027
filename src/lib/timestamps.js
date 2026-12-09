// Editorial timestamps describe Montana events. Keep the display independent
// of the build machine and browser timezone; date-only legislative fields use
// their existing calendar-date formatters separately.
const date = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/Denver', month: 'short', day: 'numeric', year: 'numeric',
});
const time = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/Denver', hour: 'numeric', minute: '2-digit', hour12: true,
});

export const articleDate = value => value ? date.format(new Date(value)) : null;
export const updateTime = value => `${time.format(new Date(value))} ${date.format(new Date(value))}`.replace(/\s/g, ' ');
