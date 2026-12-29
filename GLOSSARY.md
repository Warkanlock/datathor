# datathor

A local mock lets you test how a client handles a sequence of HTTP responses.

## Language

**Spec**
A description of the entities, routes, authentication, and response shapes for one mock.

**Seed**
A number that selects a repeatable dataset for a given **spec** and generator version.

**Envelope**
The part of a response that holds records and page metadata. A bare array contains only records.

**Page walk**
A sequence of requests for one collection. Each response tells the client how to continue or stop.

**Fault**
A rule that changes matching responses for a set number of requests. It can simulate a refusal, delay, short page, or interrupted connection.

**Skeleton**
An incomplete **spec** made from a list of entities. A gap identifies a choice that the input leaves open.
