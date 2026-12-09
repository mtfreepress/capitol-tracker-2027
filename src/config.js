import { siteUrl, siteYear, sessionYear } from './config/session';
// export const metaData = {
//     siteTitle: 

// TODO: Update this
export const metaData = {
    baseUrl: siteUrl,
}

// TODO - update this link to a to a new one
export const headerDonateLink = "https://montanafreepress.org/donate?utm_source=website&utm_medium=electionguide&utm_campaign=2024-ElectionGuide-Header"

export const footerLogoUrl = 'https://montanafreepress.org/wp-content/uploads/2020/05/website-footer-logo-1.png'

export const footerMenus = [
    {
        label: 'Projects',
        items: [
            {
                label: 'The Long Streets Project',
                url: 'https://montanafreepress.org/long-streets/',
            },
            {
                label: `${sessionYear} Capitol Tracker`,
                url: `${siteUrl}/`,
            },
            {
                label: 'Shared State',
                url: 'https://montanafreepress.org/election/',
            },

            {
                label: 'The Session',
                url: 'https://montanafreepress.org/the-session/',
            },
        ]
    },
    {
        label: 'About',
        items: [
            {
                label: 'About MTFP',
                url: 'https://montanafreepress.org/about-mtfp/',
            },
            {
                label: 'Jobs',
                url: 'https://montanafreepress.org/jobs/',
            },
            {
                label: 'Publish our work',
                url: 'https://montanafreepress.org/publish-our-work/',
            },
            {
                label: 'Contact us',
                url: 'https://montanafreepress.org/contact/',
            }
        ]
    },
    {
        label: 'Join',
        items: [
            {
                label: 'Subscribe',
                url: 'https://montanafreepress.org/sign-up/',
            },
            {
                label: 'Donate',
                url: `https://montanafreepress.org/donate?utm_source=website&utm_medium=capitoltracker&utm_campaign=${siteYear}-CapitolTracker-donate-footer`,
            }
        ]
    }
]
