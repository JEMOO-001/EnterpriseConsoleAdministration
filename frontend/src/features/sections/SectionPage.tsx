import { ArrowRight, Check, Construction } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { ConsoleSection } from '../../config/sections'
import { PageHeading } from '../../components/PageHeading'
export function SectionPage({ section }: { section: ConsoleSection }) {
  return (
    <>
      <PageHeading title={section.title} description={section.description} />
      <section className="planned-section">
        <Construction size={32} className="planned-icon" />
        <h2>This section is planned</h2>
        <p>
          The navigation is ready. Live data and administration actions for this section will arrive
          in a later increment.
        </p>
        <ul>
          {section.capabilities.map((capability) => (
            <li key={capability}>
              <Check size={17} aria-hidden="true" />
              <span>{capability}</span>
            </li>
          ))}
        </ul>
        <Link className="button button-secondary" to="/health">
          Open connected health checks
          <ArrowRight size={16} />
        </Link>
      </section>
    </>
  )
}
