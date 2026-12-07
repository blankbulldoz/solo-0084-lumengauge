from .values import unique


class Context:
    def __init__(self, portfolio):
        self.portfolio = portfolio
        self.optics = unique(portfolio['optics'], 'id', '光模块')
        self.segments = unique(portfolio['segments'], 'id', '器件')
        self.channels = unique(portfolio['channels'], 'id', '光路')

    def channel(self, identity):
        if identity not in self.channels:
            raise ValueError('未知光路')
        return self.channels[identity]

    def endpoints(self, channel, direction):
        source, target = ('a', 'b') if direction == 'ab' else ('b', 'a')
        return self.optics[channel[source]], self.optics[channel[target]]
