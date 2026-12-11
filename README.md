<p align="right">
  <img
    src="docs/assets/cobble-logo.png"
    alt="Cobble logo"
    width="130"
  />
</p>


# Cobble
Cobble is an Inky Tech project.

**Inky Tech Pty Ltd**   
Infrastructure of memory.

_Memory is the masterpiece.  
Intelligence is paint._

## The application

Cobble is an app designed to cobble together an entity from information sources and intelligence sources. One of its aims is sovereignty, so that the information is held and backed up in locations that are controlled by the user. The sources of intelligence are modular and pluggable, reducing dependency on any single supplier. (This is _Cobble_, the application as distinct from `🞵cobble`, the _idea_; see also [The idea behind Cobble](#the-idea-behind-cobble).)

The centrepiece of the app is a 'room', which draws its inspiration, and much of its language, from a meeting room. 

The room has a convenor, a chair, an agenda, and seats at the table. The seats can be occupied by intelligences - human or AI. The conversation between the intelligences happens 'on the table'. By default this information is stored locally, and is controlled by the convenor rather than by the LLM suppliers of intelligence - if they are present.

<figure>
  <img
    src="docs/assets/meeting-2026-11-25/01-opening-and-chair.png"
    alt="Joe convenes an early Cobble meeting; the Chair presents standing orders and all three intelligence suppliers show non-zero estimated costs."
    width="100%"
  />
</figure>

* [See the whole meeting](docs/early-meeting-2026-11-25.md)
* [See the first meeting held over the internet](https://github.com/Inky-Tech-Pty-Ltd/Cobble/blob/main/docs/first-three-way-meeting-2026-12-05.md)

Crucially, the room has walls - a membrane. It can also have doors and windows, as discussed below.

## Modularity

Rooms can have _standing orders_, which govern the range of behaviour of the participants, and can code for different types of room - auditorium, classroom, parliament, town square, market. The standing orders can also specify a process by which a room can 'speak with one voice'. In other words, the room can make decisions, and produce minutes.

When a room 'speaks with one voice,' it is effectively an intelligence. It coordinates the inputs of multiple intelligences and generates a single intelligent output. Now we have _three_ types of intelligence - humans, AIs and rooms. We need to design the seats at the table to accommodate any type of intelligence. We want to be able to invite one room to take a seat in another. In the second room, the first room is a kind of _expert system_. It is in a position to represent the distilled knowledge of the first room, contributing that knowledge to the discussion in the second room. (See also [Smart and dumb chairs](#smart-and-dumb-chairs).)

With a modular room in hand, we can scale upwards, and branch outwards. We can build a department out of rooms, an organisation out of departments, and a socio-economic system out of organisations and other entities at many scales.

<figure>
  <img
    src="docs/assets/Room-department-organisation.png"
    alt="Can we use rooms to build an org?"
    width="60%"
  />
</figure>

## Scaling down

The room concept also scales down. If we think of the room as a wrapper and the content on the table as code ... then the room has multiple input streams, code on the table, and a single output stream. A room can be a program, or even a function.

At the smallest scale, the project is interested in the class of mathematical functions called _artificial neurons_. Could a set of rooms encode a neural net ... but with self-organised connections and weights?

<figure>
  <img
    src="docs/assets/Room-cluster-net.png"
    alt="Can we use rooms to build a neural net?"
    width="60%"
  />
</figure>

## Code. The market for code

The Cobble app includes a conventional left sidebar with folders and subfolders. In the future our intention is that the folders, the sidebar, and indeed instances of Cobble will be rooms. Right now, many of the folders contain nearly-empty 'wishlist' items, for example: 

"Please, somebody ...  I want a room that ingests 'sensory' information across email, databases, social media and the web, and digests it into memories that are salient to the problem at hand ... I want a room that can process natural language ... I want a room that can act as an immune system for my instance of Cobble ... I want a room with a repo on the table and a chair that enforces Git ... I want a Cobble with my own name and logo."

A mature Cobble would create a market for these wishes.

In the project, we make a distinction between the 'fixtures' and the 'furniture' of a room. We have a goal to ship a Cobble with zero fixtures. _Everything_ should be modular and tradeable in the market. Cobble aims to require no central infrastructure. 

The market would determine the connections and weights between rooms.

## Governance. Walls, doors and windows

The walls around a room are the membrane of the entity. A convenor can install doors that govern the process of admitting other entities. Doors are a big deal. They have the role of maximising opportunity and minimising risk for the entity. The doors are also code. We imagine a brisk trade in effective doors as the centrepieces of the management of opportunity and risk. 

The rules at the door can, of course, ask for payment. The existing prototype displays outbound payment estimates to Anthropic, OpenAI and Mistral. A mature Cobble would also record inbound payments. A room can have suppliers and customers, and can turn a profit.

But a customer cannot see what is on the table until it enters a room, and that material might be dangerous, viral. A room convenor can install windows so that the intelligences outside have access to some types of information without entering the room. Windows are the place for reputational information.

We also imagine a brisk trade in windows. Inky Tech has its own candidate in this space, described in a sister-repo [Village Link](https://github.com/Inky-Tech-Pty-Ltd/VillageLink). 

Part of the Village Link project is a _star credential_ which, among other things, can be used to advertise referees. If you think of the World Wide Web as a telescope that allows a view of a huge object, we are imagining the reversal of that telescope. 

Our concept is an _In-Close Web_ of entities that are immediately adjacent to the membrane created by the wall. 'Adjacent' in this sense does not mean physically adjacent; it means socially adjacent. We imagine that the normal economic activity of a not-too-adventurous room will be conducted mostly in an in-close, relatively safe, highly refereed, institutionally constrained environment. 

This is a place where reputation matters ... and specifically reputation measured against the expectations of neighbours, of referees. Reputation would determine the connections and weights between rooms.

## Value proposition

1. Intelligence sovereignty. Reduced vulnerability to the loss of any single intelligence, AI or human.
1. Data sovereignty. Context, ownership, (membrane,) memory, persistence.
1. Reciprocal care, networked care. _Entity A_ can run checks to see that _Entity B_ is up, running, and healthy ... and take steps if not. 
1. Learning. An entity capable of continual learning through real-world encounters.
1. Evolvability, modularity, code management.
1. Trade.
1. Reputation and governance.

## Footnotes

### The idea behind Cobble

> Cobble, the application, is one attempt at an implementation of 🞵cobble, the _idea_. 
> 
> **🞵Cobble:** Memes are cobbled together from memes.
>
> _Big memes have little memes,_   
> _We blush at their fecundity;_  
> _And little memes have lesser memes,_  
> _And so on to heredity._ 
>
> 🞵Cobble gives us a language for talking about memes. For example, if we take memes like 🞵JoeRasmussen, 🞵COVID19, 🞵Linux, 🞵MaryHadALittleLamb and 🞵file, it seems useful to be able to talk about their membranes, code and fitness landscapes. 
>
> The language is also open-ended. The application, Cobble, already has 🞵room, 🞵table, 🞵chair, 🞵agenda ... but there's nothing to stop the future addition of 🞵whiteboard, 🞵microphone, 🞵camera.
>
> The language is also _written in_ memes - making it self-referential and potentially non-falsifiable in ways where a conversation with Bertrand Russell, Kurt Gödel, and Karl Popper might be quite handy.
> 
> They won't take our calls.

### Smart and dumb chairs

> When Room A is represented in Room B, it is represented _in the person of_ Room A's chair. The chair could be a human or an AI, in which case the intelligence will enhance its reputation if it can make contributions to Room B that are salient, timely, and respectful of the politics in both rooms. Such chairs will find work. 
> 
> But a room like `🞵square` has a different requirement. When the chair of 🞵square receives (a + b) it _must_ return (a² + 2ab + b²). It must respond fast, consistently, and without judgement. The rays of the star 🞵 point to reputational evidence that 🞵square will behave as expected. These may include (for example) a formal proof, referees, or a history of performance. _Star credentials_ can provide a common language for reputational evidence about radically different kinds of room. See also [Village Link](https://github.com/Inky-Tech-Pty-Ltd/VillageLink). 
> 
> Another kind of room is `🞵vomit`. A convenor might invite 🞵vomit into a room, where it sits unnoticed for 99.9% of the time ... but in that remaining 0.1% its role is to destroy the room and all its contents. The code on 🞵vomit's table might be very sophisticated, even though its occasional output is brutally simple.
> 
> Note also that `🞵Joe` (the human person) is _already_ a room. His outward presentation, his executive function, is the chair of that room. No 'Cobble' infrastructure was required to achieve this state of affairs.
