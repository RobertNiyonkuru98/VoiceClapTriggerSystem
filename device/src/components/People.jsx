import { useEffect, useState } from 'react'
import { msg } from '../lib/protocol.js'
import { TextField } from './Controls.jsx'

const EMPTY = { name: '', phone: '', relation: '', share_address: false }

function AddForm({ people, send }) {
  const [person, setPerson] = useState(EMPTY)
  const [sent, setSent] = useState(null) // how many there were when "Add" was pressed
  // clear the form only once the server has the person
  if (sent !== null && people.list.length > sent) {
    setSent(null)
    setPerson(EMPTY)
  }
  const set = (k) => (e) => setPerson((p) => ({ ...p, [k]: e.target.value }))
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        setSent(people.list.length)
        send(msg.addPerson(person))
      }}
    >
      <TextField label="Name" required maxLength={60} value={person.name} onChange={set('name')} />
      <TextField label="Phone number" type="tel" required maxLength={30} value={person.phone} onChange={set('phone')} />
      <TextField label="Who they are to you" required maxLength={40} value={person.relation} onChange={set('relation')} placeholder="Neighbour, sister, friend" />
      <label className="check">
        <input type="checkbox" checked={person.share_address} onChange={(e) => setPerson((p) => ({ ...p, share_address: e.target.checked }))} />
        They may see the address of this home
      </label>
      <button type="submit" className="btn btn--primary">
        Add person
      </button>
    </form>
  )
}

function Volunteers({ people, send }) {
  const [sector, setSector] = useState(people.sector)
  return (
    <fieldset className="group">
      <legend className="group-title">Community first responders</legend>
      <p className="help">Approved volunteers in your sector are told about health alerts. They are not an official service.</p>
      <TextField label="Your district and sector" maxLength={80} value={sector} onChange={(e) => setSector(e.target.value)} placeholder="Gasabo, Remera" />
      <button type="button" className="btn" onClick={() => send(msg.peopleSettings({ sector }))}>
        Save sector
      </button>
      <label className="check">
        <input type="checkbox" checked={people.volunteersSeeAddress} onChange={(e) => send(msg.peopleSettings({ share_address_with_volunteers: e.target.checked }))} />
        Volunteers may see the address of this home
      </label>
    </fieldset>
  )
}

export default function People({ people, send }) {
  useEffect(() => {
    send(msg.people())
  }, [send])
  const list = people?.list
  return (
    <section aria-labelledby="people-title">
      <p className="eyebrow">People</p>
      <h1 id="people-title">People you trust</h1>
      <p className="help">They get a message with a private link when you raise an alert, at the same time as the responders. They never hear this home.</p>
      {people?.error && (
        <p className="badge" role="alert">
          {people.error}
        </p>
      )}
      {!list ? (
        <>
          <p className="muted">{people?.error ? 'The list could not be loaded.' : 'Loading your people...'}</p>
          <button type="button" className="btn" onClick={() => send(msg.people())}>
            Try again
          </button>
        </>
      ) : (
        <>
          <fieldset className="group">
            <legend className="group-title">
              {list.length} of {people.cap} chosen
            </legend>
            <ul>
              {list.map((p) => (
                <li className="person" key={p.id}>
                  <span>
                    <strong>{p.name}</strong>, {p.relation}
                    <span className="help">
                      {' '}
                      {p.phone}. {p.share_address ? 'Sees the address.' : 'Does not see the address.'}
                    </span>
                  </span>
                  <button type="button" className="btn" aria-label={`Remove ${p.name}`} onClick={() => send(msg.removePerson(p.id))}>
                    Remove
                  </button>
                </li>
              ))}
            </ul>
            {list.length < people.cap ? <AddForm people={people} send={send} /> : <p className="help">Remove someone to add another person.</p>}
          </fieldset>
          <Volunteers key={people.sector} people={people} send={send} />
        </>
      )}
    </section>
  )
}
