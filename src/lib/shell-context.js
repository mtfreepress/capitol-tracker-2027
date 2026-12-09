import React, { createContext, useContext } from 'react';

const ShellDataContext = createContext({
  contact: { text: '' },
  header: { updateTime: null },
  navigation: {
    house: { republicans: 0, democrats: 0 },
    senate: { republicans: 0, democrats: 0 },
  },
});

export const ShellDataProvider = ({ value, children }) => (
  <ShellDataContext.Provider value={value || {}}>
    {children}
  </ShellDataContext.Provider>
);

export const useShellData = () => useContext(ShellDataContext);
