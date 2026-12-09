import React from 'react';

const BASE_PATH = process.env.BASE_PATH || '';

const withBasePath = href => {
  if (typeof href !== 'string') return href;
  if (
    !href ||
    href.startsWith('#') ||
    href.startsWith('//') ||
    /^[a-z][a-z0-9+.-]*:/i.test(href)
  ) {
    return href;
  }
  if (!BASE_PATH || href === BASE_PATH || href.startsWith(`${BASE_PATH}/`)) {
    return href;
  }
  return href.startsWith('/') ? `${BASE_PATH}${href}` : `${BASE_PATH}/${href}`;
};

const InternalLink = React.forwardRef(function InternalLink(
  {
    href,
    as,
    prefetch,
    replace,
    scroll,
    shallow,
    locale,
    passHref,
    legacyBehavior,
    onNavigate,
    ...props
  },
  ref
) {
  return <a ref={ref} href={withBasePath(as || href)} {...props} />;
});

export default InternalLink;
